"""Associate local inventory with shop variants without changing stock prices."""

import http.client
import os
import re
import time
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, HTTPException, Response
from PIL import Image
from pydantic import Field
from sqlalchemy import select

from . import bambu, reports
from . import models as m
from .auth import DB, Editor, Viewer
from .overview import ShoppingQuantity
from .schemas import Input

router = APIRouter(tags=["Shop"])


class Assignment(Input):
    sku: str | None = Field(default=None, pattern=r"^([0-9]{5,25}|-)$")


class Watch(Input):
    target: int | None = Field(default=None, strict=True, gt=0, le=999999)
    restock: bool = False


OPT_OUT = "-"
CODE = re.compile(r"\b\d{5}\b")
REFILL = re.compile("refill|nachfüll", re.IGNORECASE)
SPOOL = re.compile("with spool|mit spule", re.IGNORECASE)


class Variant(NamedTuple):
    sku: str
    codes: frozenset[str]
    color: str
    series: str
    refill: bool
    spool: bool


def normalize(value):
    return "".join(ch for ch in value.casefold() if ch.isalnum())


def catalog(rows) -> list[Variant]:
    """Prepare the shop rows once per request instead of once per product."""
    out = []
    for sku, r in rows.items():
        name = str(r.get("name", ""))
        color = name.split(" - ")[-1].split(" / ")[0].split("(")[0]
        out.append(
            Variant(
                sku,
                frozenset(CODE.findall(name)),
                normalize(color),
                normalize(str(r.get("series", ""))),
                bool(REFILL.search(name)),
                bool(SPOOL.search(name)),
            )
        )
    return out


def match(p, brand, rows, variants: list[Variant] | None = None):
    if p.bambu_sku:
        # The opt-out marker means "no shop variant", never a real SKU.
        return None if p.bambu_sku == OPT_OUT else p.bambu_sku
    if p.shop.startswith("https://eu.store.bambulab.com/"):
        query = parse_qs(urlsplit(p.shop).query)
        sku = (query.get("id") or query.get("variant") or [""])[0]
        if sku in rows:
            return sku
    if normalize(brand) not in ("bambu", "bambulab"):
        return None
    text = f"{p.material} {p.name} {p.variant} {p.color_name}"
    codes = set(CODE.findall(text))
    plain = normalize(text)
    color = normalize(p.color_name)
    refill = bool(REFILL.search(text))
    spool = bool(SPOOL.search(text))
    matches = []
    for v in catalog(rows) if variants is None else variants:
        if not codes.intersection(v.codes) and (
            codes or v.color != color or v.series not in plain
        ):
            continue
        if (refill and not v.refill) or (spool and not v.spool):
            continue
        matches.append(v.sku)
    return matches[0] if len(matches) == 1 else None


def live(cache):
    if not cache or os.getenv("BAMBU_SHOP") != "1":
        return {}
    if (m.utcnow() - cache.checked).total_seconds() > 8 * 3600:
        return {k: {**v, "stale": True} for k, v in cache.offers.items()}
    return cache.offers


@router.get("/offers")
def offers(db: DB, user: Viewer):
    cache = db.get(m.ShopCache, 1)
    rows = live(cache)
    brands = {b.id: b.name for b in db.scalars(select(m.Brand))}
    variants = catalog(rows)
    products = {}
    for p in db.scalars(select(m.Product)):
        sku = match(p, brands[p.brand_id], rows, variants)
        products[p.id] = {
            "sku": sku,
            "manual": p.bambu_sku,
        }
    return {
        "enabled": os.getenv("BAMBU_SHOP") == "1",
        "running": bambu.running.locked(),
        "checked": cache.checked if cache else None,
        "errors": cache.errors if cache else 0,
        "rows": rows,
        "products": products,
        "watches": {
            w.sku: {"target": w.target, "restock": w.restock, "name": w.name}
            for w in db.scalars(select(m.ShopWatch))
        },
        "channels": bool(
            db.scalar(select(m.Channel.id).filter_by(enabled=True).limit(1))
        )
        and os.getenv("NOTIFY_SECONDS", "60") != "0",
    }


@router.put("/shopping/bambu/{sku}", status_code=204)
def set_bambu_quantity(sku: str, body: ShoppingQuantity, db: DB, user: Editor) -> None:
    with reports.lock:
        entry = db.scalar(select(m.ShopItem).filter_by(sku=sku))
        if entry:
            if body.quantity:
                entry.quantity = body.quantity
            else:
                db.delete(entry)
        elif body.quantity:
            row = live(db.get(m.ShopCache, 1)).get(sku)
            if not row or row.get("stale"):
                raise HTTPException(404)
            db.add(
                m.ShopItem(
                    sku=sku, name=row["name"], url=row["url"], quantity=body.quantity
                )
            )
        else:
            return
        db.commit()
        reports.changed()


@router.get("/offers/{sku}/photo")
def photo(sku: str, db: DB, user: Viewer):
    row = live(db.get(m.ShopCache, 1)).get(sku, {})
    # Do not hold a database connection during a CDN request.
    db.close()
    for source in ("photo", "swatch"):
        if not row.get(source):
            continue
        try:
            return Response(
                bambu.thumbnail(row[source]),
                media_type="image/webp",
                headers={"Cache-Control": "private, max-age=86400"},
            )
        except bambu.Busy:
            raise HTTPException(
                503, "Shop images are busy", headers={"Retry-After": "5"}
            ) from None
        except (
            ValueError,
            OSError,
            http.client.HTTPException,
            Image.DecompressionBombError,
        ):
            continue
    raise HTTPException(404)


@router.put("/offers/{product_id}", status_code=204)
def assign(product_id: int, body: Assignment, user: Editor, db: DB) -> None:
    with reports.lock:
        p = db.get(m.Product, product_id)
        if p is None:
            raise HTTPException(404)
        if body.sku not in (None, "-") and body.sku not in live(db.get(m.ShopCache, 1)):
            raise HTTPException(422)
        p.bambu_sku = body.sku
        db.commit()
        reports.changed()


@router.put("/offers/{sku}/watch", status_code=204)
def watch(sku: str, body: Watch, db: DB, user: Editor) -> None:
    with reports.lock:
        existing = db.scalar(select(m.ShopWatch).filter_by(sku=sku))
        if not body.target and not body.restock:
            if not existing:
                return
            db.delete(existing)
        else:
            row = live(db.get(m.ShopCache, 1)).get(sku)
            if not row:
                raise HTTPException(404)
            item = existing or m.ShopWatch(sku=sku)
            item.name = row["name"]
            item.target = body.target
            item.restock = body.restock
            db.add(item)
        db.commit()
        reports.changed()


def undecided_alerts(db) -> set[str]:
    """Shop alerts that missing or old prices neither confirm nor resolve.

    Without them every shop outage would send the same alerts once more.
    """
    rows = live(db.get(m.ShopCache, 1))
    out = set()
    for watch in db.scalars(select(m.ShopWatch)):
        row = rows.get(watch.sku)
        if row and not row.get("stale"):
            continue
        if watch.target:
            out.add(f"price:bambu:{watch.sku}")
        if watch.restock and row:
            out.add(f"restock:bambu:{watch.sku}:{row['back']}")
    return out


def shop_alerts(db, english):
    watched = list(db.scalars(select(m.ShopWatch)))
    if not watched:
        return {}
    rows = live(db.get(m.ShopCache, 1))
    out = {}
    for p in watched:
        r = rows.get(p.sku)
        if not r or r.get("stale") or not r["available"]:
            continue
        label = f"Bambu · {r['name']} · {r['price'] / 100:.2f} EUR"
        if p.target and r["price"] <= p.target:
            out[f"price:bambu:{p.sku}"] = (
                ("Target price reached" if english else "Wunschpreis erreicht")
                + " · "
                + label
            )
        if p.restock and r["back"] > time.time() - 86400:
            out[f"restock:bambu:{p.sku}:{r['back']}"] = (
                ("Back in stock" if english else "Wieder verfügbar") + " · " + label
            )
    return out
