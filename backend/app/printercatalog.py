"""Printer catalog API: list the mirrored models and serve their pictures."""

from typing import Annotated, cast

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import CursorResult, func, select, update

from . import catalogsync as cs
from . import models as m
from . import printersync as ps
from .auth import DB, Editor, Viewer
from .printers import admin

router = APIRouter(tags=["Printer catalog"])

# Pictures change rarely; a day keeps refreshes cheap without going stale.
IMAGE_CACHE = "private, max-age=86400"


def source_info(source: m.PrinterCatalogSource, full: bool) -> dict:
    shown = {
        "name": ps.parts(source.url)[0],
        "synced": source.synced,
        "count": source.count,
        "status": source.status,
    }
    return {**shown, "message": source.message} if full else shown


def summary(e: m.PrinterModel) -> dict:
    return {
        "id": e.id,
        "ref": e.ref,
        "manufacturer": e.manufacturer,
        "series": e.series,
        "name": e.name,
        "full_name": e.full_name,
        "model_id": e.model_id,
        "connectable": e.connectable,
        "protocol": ps.PROTOCOLS.get(e.vendor) if e.connectable else None,
        "picture": e.image_status != "missing",
    }


@router.get("/printer-catalog")
def listing(db: DB, user: Viewer):
    """All models at once: a few hundred rows, grouped and searched client-side."""
    sources = db.scalars(
        select(m.PrinterCatalogSource).order_by(m.PrinterCatalogSource.id)
    )
    order = (
        func.lower(m.PrinterModel.manufacturer),
        func.lower(m.PrinterModel.series),
        m.PrinterModel.name,
    )
    models = db.scalars(select(m.PrinterModel).order_by(*order))
    return {
        "enabled": bool(ps.repo()),
        "sources": [source_info(s, user.role == "admin") for s in sources],
        "models": [summary(e) for e in models],
    }


@router.get("/printer-catalog/{mid}/image")
def image(
    mid: int,
    db: DB,
    user: Viewer,
    ref: Annotated[str, Query(max_length=400)] = "",
):
    """The model's cover; ref ties the URL (and its cache) to one model."""
    entry = db.get(m.PrinterModel, mid)
    if entry is None or entry.image_status == "missing":
        raise HTTPException(404)
    if ref and ref != entry.ref:
        raise HTTPException(404)
    if entry.image_status == "ok" and entry.image:
        return picture(entry.image)
    configured = ps.repo()
    if not configured:
        raise HTTPException(404)
    model_ref, vendor, full_name = entry.ref, entry.vendor, entry.full_name
    db.rollback()  # release the connection while downloading
    try:
        data = ps.cover(configured, vendor, full_name)
    except cs.FAILURES:
        raise HTTPException(503, "image_unavailable")
    # A refresh may have replaced the row meanwhile: store only on the same
    # model, in one statement, and never serve a picture for another one.
    stored = cast(
        CursorResult,
        db.execute(
            update(m.PrinterModel)
            .where(m.PrinterModel.id == mid, m.PrinterModel.ref == model_ref)
            .values(image=data, image_status="ok" if data else "missing")
        ),
    )
    db.commit()
    if not stored.rowcount:
        raise HTTPException(503, "image_unavailable")
    if not data:
        raise HTTPException(404)
    return picture(data)


def picture(data: bytes) -> Response:
    return Response(
        data, media_type="image/png", headers={"Cache-Control": IMAGE_CACHE}
    )


@router.post("/printer-catalog/sync")
def refresh(db: DB, user: Editor, force: bool = False):
    """Refresh now; force accepts a library that shrank sharply on purpose."""
    admin(user)
    if not ps.repo():
        raise HTTPException(409, "catalog_printers_disabled")
    if not ps.sync(db, force):
        raise HTTPException(409, "catalog_busy")
    return listing(db, user)
