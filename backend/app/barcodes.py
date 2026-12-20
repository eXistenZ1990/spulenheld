"""Manufacturer barcodes (EAN/UPC/GTIN) that identify a product when scanned."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from . import models as m
from . import reports
from . import schemas as s
from .auth import DB, Editor

router = APIRouter(tags=["/products"])
MAX_BARCODES = 20


def ensure_unique(db, product_id: int | None, codes: list[str]) -> None:
    """Refuse codes that another product already carries."""
    wanted = {s.gtin(code) for code in codes}
    if not wanted:
        return
    for other in db.scalars(select(m.Product)):
        if other.id != product_id and wanted & {s.gtin(c) for c in other.barcodes}:
            raise HTTPException(409, "conflict_barcode")


@router.post("/products/{item_id}/barcodes", response_model=s.ProductOut)
def add_barcode(item_id: int, body: s.BarcodeIn, db: DB, user: Editor):
    """Remember a scanned code for a product; repeating it changes nothing."""
    with reports.lock:
        row = db.get(m.Product, item_id)
        if row is None:
            raise HTTPException(404)
        if s.gtin(body.code) in {s.gtin(c) for c in row.barcodes}:
            return row
        if len(row.barcodes) >= MAX_BARCODES:
            raise HTTPException(409)
        ensure_unique(db, row.id, [body.code])
        row.barcodes = [*row.barcodes, body.code]
        db.commit()
        reports.changed()
        return row
