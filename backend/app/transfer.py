"""Portable inventory exports. Keep account, printer and session details out."""

import csv
import json
import re
from io import StringIO
from typing import Literal

from fastapi import APIRouter, Body, HTTPException, Response
from sqlalchemy import select

from . import drying, reports
from . import models as m
from . import schemas as s
from .auth import DB, Editor, Viewer

router = APIRouter(tags=["Inventory transfer"])
types: dict[str, tuple[type[m.Entity], type[s.Input]]] = {
    "brands": (m.Brand, s.Brand),
    "locations": (m.Location, s.Location),
    "products": (m.Product, s.Product),
    "spools": (m.Spool, s.Spool),
    "empties": (m.EmptySpool, s.EmptySpool),
}
# Kinds that exports of older versions lack.
LATER = frozenset({"empties"})
# Kinds with unique names: an import reuses the entry instead of adding one.
NAMED: dict[str, type[m.Brand] | type[m.EmptySpool]] = {
    "brands": m.Brand,
    "empties": m.EmptySpool,
}
Format = Literal["json", "csv", "spoolman"]
# Unique tag columns of spools; a re-imported export repeats them.
TAGS = ("tray_uuid", "tag_uid", "nfc_id")


def inventory(db):
    return {
        kind: [
            {
                "id": row.id,
                **schema.model_validate(row, from_attributes=True).model_dump(
                    mode="json"
                ),
            }
            for row in db.scalars(select(model).order_by(model.id))
        ]
        for kind, (model, schema) in types.items()
    }


def cell(value):
    if isinstance(value, list):
        return ",".join(value)
    if isinstance(value, str) and value.startswith(
        ("=", "+", "-", "@", "'", "\t", "\r", "\n")
    ):
        return "'" + value
    return value


@router.get("/export/{fmt}")
def export_data(fmt: Literal["csv", "json"], db: DB, user: Viewer):
    data = inventory(db)
    headers = {"Content-Disposition": "attachment; filename=spulenheld." + fmt}
    if fmt == "json":
        return Response(
            json.dumps(data, ensure_ascii=False),
            media_type="application/json",
            headers=headers,
        )
    buf = StringIO(newline="")
    fields = sorted(
        {key for _, schema in types.values() for key in schema.model_fields}
    )
    writer = csv.DictWriter(buf, fieldnames=["kind", "id", *fields])
    writer.writeheader()
    for kind, rows in data.items():
        for row in rows:
            writer.writerow({"kind": kind, **{k: cell(v) for k, v in row.items()}})
    return Response(
        buf.getvalue().encode("utf-8-sig"), media_type="text/csv", headers=headers
    )


def parse_csv(text):
    data: dict[str, list] = {key: [] for key in types}
    for row in csv.DictReader(StringIO(text, newline="")):
        kind = row["kind"]
        entry: dict[str, object] = {"id": int(row["id"])}
        for key in types[kind][1].model_fields:
            value = row.get(key)
            if value:
                entry[key] = (
                    value.split(",")
                    if key in ("colors", "barcodes")
                    else value.removeprefix("'")
                )
        data[kind].append(entry)
    return data


def spoolman(rows):
    if not isinstance(rows, list):
        raise TypeError()
    result: dict[str, list] = {key: [] for key in types}
    brands: dict[str, int] = {}
    locations: dict[str, int] = {}
    products: dict[str, int] = {}
    for row in rows:
        f = row["filament"]
        brand = (f.get("vendor") or {}).get("name") or "Spoolman"
        if brand not in brands:
            brands[brand] = len(brands) + 1
            result["brands"].append(
                {"id": brands[brand], "name": brand, "tare": f.get("spool_weight") or 0}
            )
        location = row.get("location")
        if location and location not in locations:
            locations[location] = len(locations) + 1
            result["locations"].append({"id": locations[location], "name": location})
        key = str(f["id"])
        if key not in products:
            products[key] = len(products) + 1
            colors = f.get("multi_color_hexes") or f.get("color_hex") or "808080"
            if isinstance(colors, str):
                colors = re.split(r"[,;]", colors)
            result["products"].append(
                {
                    "id": products[key],
                    "brand_id": brands[brand],
                    "name": f.get("name") or "Spoolman " + key,
                    "material": f.get("material") or "N/A",
                    "colors": ["#" + v.strip().lstrip("#")[:6] for v in colors],
                    "diameter": f.get("diameter") or 1.75,
                    "density": f.get("density") or 1.24,
                    "price": f.get("price"),
                    "notes": f.get("comment") or "",
                }
            )
        used = float(row.get("used_weight") or 0)
        initial = float(
            row.get("initial_weight")
            or f.get("weight")
            or ((row.get("remaining_weight") or 0) + used)
            or 1000
        )
        remaining = row.get("remaining_weight")
        if remaining is None:
            remaining = max(0, initial - used)
        result["spools"].append(
            {
                "id": row["id"],
                "product_id": products[key],
                "location_id": locations.get(location),
                "price": row.get("price"),
                "initial": initial,
                "remaining": remaining,
                "tare": row["spool_weight"]
                if row.get("spool_weight") is not None
                else f.get("spool_weight") or 0,
                "batch": str(row.get("lot_nr") or ""),
                "opened": str(row["first_used"])[:10]
                if row.get("first_used")
                else None,
                "status": "archived"
                if row.get("archived")
                else "empty"
                if not remaining
                else "active"
                if used
                else "new",
                "notes": row.get("comment") or "",
            }
        )
    return result


def load(db, data, user):
    if not set(types) - LATER <= set(data) <= set(types):
        raise ValueError()
    refs = {
        "brand_id": "brands",
        "product_id": "products",
        "parent_id": "locations",
        "location_id": "locations",
    }
    ids: dict[str, dict[int, int]] = {key: {} for key in types}
    # Imported products are never merged, so a re-imported export would repeat codes
    # that already belong to a product; such codes are dropped from the new copy.
    taken = {s.gtin(c) for p in db.scalars(select(m.Product)) for c in p.barcodes}
    # Tag ids are unique as well: a copy loses those another spool carries.
    tags = {
        key: set(
            db.scalars(
                select(getattr(m.Spool, key)).where(getattr(m.Spool, key).is_not(None))
            )
        )
        for key in TAGS
    }
    for kind, (model, schema) in types.items():
        pending = list(data.get(kind, []))
        while pending:
            before = len(pending)
            deferred = []
            for raw in pending:
                row = dict(raw)
                old = int(row.pop("id"))
                if old in ids[kind]:
                    raise ValueError()
                if (
                    kind == "locations"
                    and row.get("parent_id") is not None
                    and row["parent_id"] not in ids[kind]
                    and int(row["parent_id"]) not in ids[kind]
                ):
                    deferred.append(raw)
                    continue
                for key, source in refs.items():
                    if row.get(key) is not None:
                        row[key] = ids[source][int(row[key])]
                check = s.SpoolIn if kind == "spools" else schema
                attrs = check.model_validate(row).model_dump()
                if kind == "products":
                    attrs["barcodes"] = [
                        c for c in attrs["barcodes"] if s.gtin(c) not in taken
                    ]
                    taken.update(s.gtin(c) for c in attrs["barcodes"])
                if kind == "spools":
                    for key in TAGS:
                        if attrs[key] in tags[key]:
                            attrs[key] = None
                        elif attrs[key] is not None:
                            tags[key].add(attrs[key])
                obj = (
                    db.scalar(select(NAMED[kind]).filter_by(name=attrs["name"]))
                    if kind in NAMED
                    else None
                )
                if obj is None:
                    obj = model(**attrs)
                    db.add(obj)
                    db.flush()
                ids[kind][old] = obj.id
                if isinstance(obj, m.Spool):
                    # Imported dates start the time in air like the form does.
                    drying.edited(db, obj, {}, user.id)
                    reports.log(db, obj, "imported", user.id, "manual")
            if len(deferred) == before:
                raise ValueError()
            pending = deferred
    return {k: len(v) for k, v in ids.items()}


@router.post("/import/{fmt}")
def ingest(
    fmt: Format,
    db: DB,
    user: Editor,
    raw: bytes = Body(media_type="application/octet-stream"),
    preview: bool = True,
):
    if len(raw) > 10000000:
        raise HTTPException(413)
    with reports.lock:
        try:
            text = raw.decode("utf-8-sig")
            data = parse_csv(text) if fmt == "csv" else json.loads(text)
            summary = load(db, spoolman(data) if fmt == "spoolman" else data, user)
            if not any(summary.values()):
                raise ValueError()
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OverflowError,
            csv.Error,
            RecursionError,
        ):
            db.rollback()
            raise HTTPException(422, "invalid inventory")
        if preview:
            db.rollback()
        else:
            db.commit()
            reports.changed()
        return summary
