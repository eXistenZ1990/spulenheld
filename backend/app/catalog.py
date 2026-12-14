"""Filament catalog API: search the mirror and take entries into the inventory.

The mirror itself is maintained by `catalogsync`. Picking an entry creates (or
reuses) a brand and product the user owns; the spool is saved through the
normal spool API.
"""

import urllib.parse
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import catalogsync as cs
from . import models as m
from . import reports
from . import schemas as s
from .auth import DB, Editor, Viewer
from .printers import admin

router = APIRouter(tags=["Catalog"])


class Choice(s.Input):
    ref: str = Field(min_length=1, max_length=400)


def enabled() -> None:
    if not cs.urls():
        raise HTTPException(409, "catalog_disabled")


def source_info(source: m.CatalogSource, full: bool) -> dict:
    """Readers get the host only: configured URLs may carry access tokens."""
    shown = {
        "name": urllib.parse.urlsplit(source.url).hostname or "",
        "synced": source.synced,
        "count": source.count,
        "status": source.status,
    }
    return {**shown, "url": source.url, "message": source.message} if full else shown


@router.get("/catalog/info")
def info(db: DB, user: Viewer):
    makers = db.execute(
        select(m.CatalogEntry.manufacturer, func.count())
        .group_by(m.CatalogEntry.manufacturer)
        .order_by(func.lower(m.CatalogEntry.manufacturer))
    )
    sources = db.scalars(select(m.CatalogSource).order_by(m.CatalogSource.id))
    return {
        "enabled": bool(cs.urls()),
        "count": db.scalar(select(func.count()).select_from(m.CatalogEntry)),
        "manufacturers": [{"name": n, "count": c} for n, c in makers],
        "sources": [source_info(x, user.role == "admin") for x in sources],
    }


def summary(e: m.CatalogEntry) -> dict:
    return {
        "id": e.id,
        "ref": e.ref,
        "manufacturer": e.manufacturer,
        "name": e.name,
        "material": e.material,
        "weight": e.weight,
        "spool_weight": e.spool_weight,
        "diameter": e.diameter,
        "colors": e.colors,
        "finish": e.finish,
    }


@router.get("/catalog")
def search(
    db: DB,
    user: Viewer,
    q: Annotated[str, Query(max_length=100)] = "",
    manufacturer: Annotated[str, Query(max_length=150)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
):
    if not cs.urls():
        return []
    query = select(m.CatalogEntry)
    if manufacturer:
        query = query.filter_by(manufacturer=manufacturer)
    for token in q.lower().split()[:8]:
        query = query.where(m.CatalogEntry.search.contains(token, autoescape=True))
    order = (
        func.lower(m.CatalogEntry.manufacturer),
        m.CatalogEntry.name,
        m.CatalogEntry.diameter,
        m.CatalogEntry.weight,
        m.CatalogEntry.ref,
    )
    return [summary(e) for e in db.scalars(query.order_by(*order).limit(limit))]


def brand_for(db: Session, entry: m.CatalogEntry) -> m.Brand:
    """Existing brand with the same name in any case, else a new one."""
    wanted = entry.manufacturer.casefold()
    for brand in db.scalars(select(m.Brand)):
        if brand.name.strip().casefold() == wanted:
            return brand
    brand = m.Brand(name=entry.manufacturer, website="", tare=entry.spool_weight or 0)
    db.add(brand)
    db.flush()
    return brand


def existing_product(db: Session, entry: m.CatalogEntry) -> m.Product | None:
    refs = [entry.ref, *entry.aliases]
    return db.scalar(
        select(m.Product)
        .where(m.Product.catalog_ref.in_(refs))
        .order_by(m.Product.id)
        .limit(1)
    )


def new_product(db: Session, entry: m.CatalogEntry, brand: m.Brand) -> m.Product:
    product = m.Product(
        brand_id=brand.id,
        name=entry.name,
        material=entry.material,
        variant="",
        color_name="",
        colors=entry.colors,
        diameter=entry.diameter,
        density=entry.density,
        nozzle_min=entry.nozzle_min,
        nozzle_max=entry.nozzle_max,
        bed_min=entry.bed_min,
        bed_max=entry.bed_max,
        drying_temp=None,
        drying_hours=None,
        tray_info_idx=None,
        price=None,
        notes="",
        image_url="",
        catalog_ref=entry.ref,
    )
    db.add(product)
    db.flush()
    return product


@router.post("/catalog/use")
def use(body: Choice, db: DB, user: Editor):
    """Create or reuse the brand and filament for a catalog entry."""
    enabled()
    with reports.lock:
        entry = cs.find(db, body.ref)
        if entry is None:
            raise HTTPException(404, "catalog_stale")
        product = existing_product(db, entry)
        if product is None:
            brand = brand_for(db, entry)
            product = new_product(db, entry, brand)
        else:
            # The user may have moved the filament to another brand since.
            brand = db.get_one(m.Brand, product.brand_id)
        db.commit()
    reports.changed()
    tare = entry.spool_weight if entry.spool_weight is not None else brand.tare
    return {
        "product_id": product.id,
        "initial": entry.weight,
        "tare": tare,
        "price": product.price,
    }


@router.post("/catalog/sync")
def refresh(db: DB, user: Editor, force: bool = False):
    """Refresh now; force accepts feeds that shrank sharply on purpose."""
    admin(user)
    enabled()
    if not cs.sync(db, force):
        raise HTTPException(409, "catalog_busy")
    return info(db, user)
