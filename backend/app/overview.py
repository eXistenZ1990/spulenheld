import os
from collections import Counter
from io import BytesIO
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, HttpUrl
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import select

from . import drying, reports
from . import models as m
from .auth import DB, Editor, Viewer
from .maintenance import maintenance
from .printers import admin
from .schemas import Input

router = APIRouter(tags=["Overview"])

# Embed the bold face bundled with ReportLab so label metrics travel with the PDF.
LABEL_FONT = "VeraBold"
pdfmetrics.registerFont(TTFont(LABEL_FONT, "VeraBd.ttf"))


class Thresholds(Input):
    grams: int = Field(default=100, ge=0, le=100000)
    humidity: int = Field(default=4, ge=1, le=5)
    days: int = Field(default=30, ge=0, le=36500)
    kwh_price: float | None = Field(default=None, ge=0, le=10)
    reserve_pct: int = Field(default=10, ge=0, le=100)
    reserve_grams: int = Field(default=10, ge=0, le=500)


# Edited in other forms: a request that omits them keeps the stored values.
KEPT = ("kwh_price", "reserve_pct", "reserve_grams")


@router.put("/limits")
def limits(body: Thresholds, user: Viewer, db: DB):
    admin(user)
    values = body.model_dump()
    current = db.get(m.Limits, 1)
    if current:
        for key in KEPT:
            if key not in body.model_fields_set:
                values[key] = getattr(current, key)
    body = Thresholds(**values)
    db.merge(m.Limits(id=1, **values))
    db.commit()
    reports.changed()
    return body


class ShoppingQuantity(Input):
    quantity: int = Field(strict=True, ge=0, le=100000)


@router.put("/shopping/{product_id}", status_code=204)
def set_shopping(product_id: int, body: ShoppingQuantity, user: Editor, db: DB) -> None:
    with reports.lock:
        product = db.get(m.Product, product_id)
        if product is None:
            raise HTTPException(404)
        product.shopping_extra = body.quantity
        db.commit()
        reports.changed()


@router.put("/shopping/{product_id}/minimum", status_code=204)
def set_minimum(product_id: int, body: ShoppingQuantity, user: Editor, db: DB) -> None:
    with reports.lock:
        product = db.get(m.Product, product_id)
        if product is None:
            raise HTTPException(404)
        product.minimum = body.quantity
        db.commit()
        reports.changed()


@router.get("/overview")
def overview(user: Viewer, db: DB):
    return summarize(db, include_manual=True)


def summarize(db, *, include_manual=False):
    stored = db.get(m.Limits, 1)
    # Without the row id, so forms can send the shown limits back.
    rules = (
        Thresholds.model_validate(stored, from_attributes=True)
        if stored
        else Thresholds()
    )
    items = {p.id: p for p in db.scalars(select(m.Product))}
    stock: Counter[int] = Counter()
    materials: Counter[str] = Counter()
    low = []
    dry = []
    # Current time in air of due spools: the inventory a page holds may be older.
    exposure = []
    weight = 0.0
    value = 0.0
    unpriced = 0
    for spool in db.scalars(
        select(m.Spool).where(
            m.Spool.status.not_in(["archived", "empty"]), m.Spool.remaining > 0
        )
    ):
        product = items[spool.product_id]
        stock[product.id] += 1
        materials[product.material] += 1
        weight += spool.remaining
        price = spool.price if spool.price is not None else product.price
        if price is None:
            unpriced += 1
        else:
            value += price * spool.remaining / spool.initial
        if spool.remaining < rules.grams:
            low.append(spool.id)
        info = drying.view(db, spool)
        if info["dry_due"]:
            dry.append(spool.id)
            exposure.append({"id": spool.id, **info})
    # Notifications and Home Assistant track automatic deficits only.
    shopping: list[dict] = []
    for p in items.values():
        deficit = max(0, p.minimum - stock[p.id])
        extra = p.shopping_extra if include_manual else 0
        if deficit or extra:
            item = {"id": p.id, "stock": stock[p.id], "need": deficit + extra}
            if extra:
                item.update(manual=extra, minimum=p.minimum)
            shopping.append(item)
    if include_manual:
        # Negative keys distinguish shopping-only rows from product IDs.
        for entry in db.scalars(select(m.ShopItem)):
            shopping.append(
                {
                    "id": -entry.id,
                    "sku": entry.sku,
                    "name": entry.name,
                    "url": entry.url,
                    "stock": 0,
                    "need": entry.quantity,
                    "manual": entry.quantity,
                }
            )
    events = list(db.scalars(select(m.Event).order_by(m.Event.id.desc()).limit(10)))
    short = short_jobs(db)
    review = [
        {"id": job.id, "name": job.name, "printer_id": job.printer_id, "printer": name}
        for job, name in db.execute(
            select(m.Job, m.Printer.name)
            .join(m.Printer, m.Printer.id == m.Job.printer_id)
            .filter(m.Job.booking == "review")
            .order_by(m.Job.id)
        )
    ]
    return {
        "count": sum(stock.values()),
        "grams": round(weight, 2),
        "value": round(value, 2),
        "unpriced": unpriced,
        "materials": materials,
        "maintenance": maintenance(db),
        "low": low,
        "dry": dry,
        "exposure": exposure,
        "shopping": shopping,
        "short": short,
        "review": review,
        "limits": rules,
        "events": events,
    }


def short_jobs(db) -> list[dict]:
    """Running prints whose filament check found a spool without enough filament."""
    out = []
    for job in db.scalars(select(m.Job).filter_by(state="running").order_by(m.Job.id)):
        check = job.check or {}
        if check.get("status") != "short":
            continue
        printer = db.get(m.Printer, job.printer_id)
        out.append(
            {
                "id": job.id,
                "name": job.name,
                "printer_id": job.printer_id,
                "printer": printer.name if printer else "",
                "items": [i for i in check.get("items", []) if i["state"] == "short"],
            }
        )
    return out


class Labels(Input):
    kind: Literal["spools", "locations"]
    ids: list[int] = Field(min_length=1, max_length=500)
    width: float = Field(default=62, ge=30, le=200)
    height: float = Field(default=29, ge=15, le=287)
    sheet: bool = False
    origin: HttpUrl | None = None


def fit(canvas, text, width, size):
    """The longest start of text that fits, found by halving: texts may hold
    thousands of characters and every reader can request 500 labels."""
    text = " ".join(text.split())
    if canvas.stringWidth(text, LABEL_FONT, size) <= width:
        return text
    low, high = 0, len(text) - 1  # the answer's length lies in [low, high]
    while low < high:
        middle = (low + high + 1) // 2
        if canvas.stringWidth(text[:middle], LABEL_FONT, size) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low]


@router.post("/labels")
def labels(body: Labels, user: Viewer, db: DB, request: Request):
    base = os.getenv("PUBLIC_URL") or str(body.origin or request.base_url)
    w, h = body.width * mm, body.height * mm
    page_w, page_h = (210 * mm, 297 * mm) if body.sheet else (w, h)
    cols = max(1, int((page_w - 10 * mm + 0.01) / w))
    rows = max(1, int((page_h - 10 * mm + 0.01) / h))
    buf = BytesIO()
    pdf = Canvas(buf, pagesize=(page_w, page_h))
    pdf.setTitle("Spulenheld")
    for n, identifier in enumerate(body.ids):
        if n and n % (cols * rows) == 0:
            pdf.showPage()
        x = (page_w - cols * w) / 2 + n % cols * w
        y = (page_h + rows * h) / 2 - (n // cols % rows + 1) * h
        if body.kind == "spools":
            spool = db.get(m.Spool, identifier)
            if not spool:
                raise HTTPException(404)
            product = db.get(m.Product, spool.product_id)
            if not product:
                raise HTTPException(409)
            lines = [
                f"S-{identifier:04}",
                product.material + " " + product.name,
                product.color_name or product.colors[0],
            ]
            path = f"/s/{identifier}"
        else:
            loc = db.get(m.Location, identifier)
            if not loc:
                raise HTTPException(404)
            lines = [f"L-{identifier:04}", loc.name, loc.description]
            path = f"/l/{identifier}"
        size = min(h - 2 * mm, w * 0.51, 34 * mm)
        qr = QrCodeWidget(
            base.rstrip("/") + path, barWidth=size, barHeight=size, barBorder=4
        )
        d = Drawing(size, size)
        d.add(qr)
        renderPDF.draw(d, pdf, x + mm, y + (h - size) / 2)
        if body.sheet:
            pdf.setStrokeColorRGB(0.82, 0.84, 0.86)
            pdf.rect(x, y, w, h)
        font = min(12, h / 5, (w - size - 3 * mm) / 4.5)
        for i, line in enumerate(lines):
            fs = font if i == 0 else font * 0.73
            pdf.setFont(LABEL_FONT, fs)
            pdf.drawString(
                x + size + mm,
                y + h / 2 + (0.78 - i * 1.13) * font,
                fit(pdf, line, w - size - 3 * mm, fs),
            )
    pdf.save()
    return Response(
        buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=spulenheld.pdf"},
    )
