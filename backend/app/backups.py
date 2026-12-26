"""Authenticated, portable snapshots of application tables and upload files."""

import base64
import hashlib
import json
import logging
import os
import tempfile
import time
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from threading import RLock
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import Date, DateTime, LargeBinary, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import drying, reports
from . import models as m
from .auth import DB, Viewer
from .db import Base, engine
from .printers import UNCONNECTED, admin

router = APIRouter(tags=["Backups"])
lock = RLock()
logger = logging.getLogger(__name__)


def root():
    return Path(os.getenv("DATA_DIR", "./data"))


def directory():
    folder = root() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cipher():
    key = os.getenv("SECRET_KEY", "")
    if len(key) < 32:
        raise HTTPException(503, "Missing SECRET_KEY")
    return Fernet(
        base64.urlsafe_b64encode(hashlib.sha256(("backup:" + key).encode()).digest())
    )


def encode(value):
    if isinstance(value, bytes):
        return base64.b64encode(value).decode()
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError()


# The catalogs mirror public data and are downloaded again.
MIRRORED = (
    "shop_cache",
    "catalog",
    "catalog_sources",
    "printer_catalog",
    "printer_catalog_sources",
)


# Tables older backups may lack, by backup version. The newest version lists
# every table, so any missing table means a truncated or edited file;
# restoring it would empty that table.
SERVICES = frozenset({"printer_services"})
DRYING = frozenset({"dryings", "drying_limits"})
EMPTIES = frozenset({"empties"})
WATCHES = frozenset({"shop_watches"}) | EMPTIES
SHOP_ITEMS = frozenset({"shop_items"}) | WATCHES
LATER = {
    1: frozenset({"channels", "cloud_accounts", "jobs", "notices"})
    | DRYING
    | SERVICES
    | SHOP_ITEMS,
    2: DRYING | SERVICES | SHOP_ITEMS,
    3: SERVICES | SHOP_ITEMS,
    4: SHOP_ITEMS,
    5: WATCHES,
    6: EMPTIES,
}
VERSION = 7
# Not backed up: logins, and the sampling clock, which restarts after a restore.
SKIPPED = ("credentials", "drying_clock", "id_floors")


def tables():
    return [
        t
        for t in Base.metadata.sorted_tables
        if t.name not in SKIPPED and t.name not in MIRRORED
    ]


def save(db):
    with lock, reports.lock:
        folder = directory()
        name = datetime.now(UTC).strftime("spulenheld-%Y%m%d-%H%M%S-%f.shb")
        data = {
            t.name: [dict(row) for row in db.execute(select(t)).mappings()]
            for t in tables()
        }
        buf = BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                "database.json",
                json.dumps({"version": VERSION, "tables": data}, default=encode),
            )
            for path in (root() / "uploads").rglob("*"):
                if (
                    path.is_file()
                    and not path.is_symlink()
                    and path.resolve().is_relative_to((root() / "uploads").resolve())
                ):
                    archive.write(path, path.relative_to(root()).as_posix())
        encrypted = cipher().encrypt(buf.getvalue())
        tmp = folder / (name + ".tmp")
        tmp.write_bytes(encrypted)
        tmp.replace(folder / name)
        return name


def decode(table, row):
    for c in table.columns:
        # Backups from older versions lack newer columns; defaults fill them.
        value = row.get(c.name)
        if value is None:
            continue
        if isinstance(c.type, LargeBinary):
            row[c.name] = base64.b64decode(value)
        elif isinstance(c.type, DateTime):
            row[c.name] = datetime.fromisoformat(value)
        elif isinstance(c.type, Date):
            row[c.name] = date.fromisoformat(value)
    if table.name == "printers":
        row["revision"] = time.time_ns() % 2000000000
        # Unconnected printers only exist in backups with this column; keep
        # a hand-trimmed row from becoming a local printer with a fake serial.
        if "connection" not in row and str(row.get("serial")).startswith(UNCONNECTED):
            row["connection"] = "none"
        row["status"] = "offline"
    return row


def check(obj):
    """Refuse truncated or foreign backups before anything is deleted."""
    if not isinstance(obj, dict) or not isinstance(obj.get("tables"), dict):
        raise TypeError("backup without tables")
    if obj.get("version") not in (*LATER, VERSION):
        raise ValueError("unsupported backup version")
    data = obj["tables"]
    optional = LATER.get(obj["version"], frozenset())
    for t in tables():
        if t.name not in data and t.name not in optional:
            raise ValueError(f"backup lacks table {t.name}")
        rows = data.get(t.name, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise TypeError(f"backup table {t.name} is malformed")
    if not any(u.get("role") == "admin" for u in data["users"]):
        raise ValueError("backup without an admin")


def sequences(db) -> dict[str, tuple[int, bool]]:
    """Point PostgreSQL id sequences past the highest stored id.

    They never move back, so labels printed for places the backup does not
    know cannot lead to new ones.

    Returns the previous positions so a failed restore can put them back:
    sequence changes are not undone by a rollback.
    """
    if db.get_bind().dialect.name != "postgresql":
        return {}
    previous = {}
    for t in tables():
        name = db.scalar(
            text("SELECT pg_get_serial_sequence(:table, 'id')"), {"table": t.name}
        )
        if not name:
            continue
        # Both names come from the catalog and SQLAlchemy metadata, not input.
        last, called = db.execute(
            text(f"SELECT last_value, is_called FROM {name}")
        ).one()
        previous[name] = (last, called)
        top = db.scalar(text(f"SELECT COALESCE(MAX(id), 0) FROM {t.name}"))
        following = max(top + 1, last + 1 if called else last)
        db.execute(
            text("SELECT setval(CAST(:name AS regclass), :value, false)"),
            {"name": name, "value": following},
        )
    return previous


def rewind(db, previous: dict[str, tuple[int, bool]]) -> None:
    """Put sequences back after a failed restore, never below their old place."""
    try:
        for name, (last, called) in previous.items():
            db.execute(
                text("SELECT setval(CAST(:name AS regclass), :value, :called)"),
                {"name": name, "value": last, "called": called},
            )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("restoring id sequences failed")


def insert(db, table, rows) -> None:
    """Insert rows grouped by their columns.

    A bulk insert takes its columns from the first row; older or trimmed
    backups may differ per row, and later rows would silently lose values.
    """
    groups: dict[frozenset, list] = {}
    for row in rows:
        groups.setdefault(frozenset(row), []).append(row)
    for group in groups.values():
        db.execute(table.insert(), group)


def upgrade_watches(tables):
    """Fold legacy product alerts into one shared watch per variant."""
    watches: dict[str, dict] = {}
    for row in tables["products"]:
        target = row.pop("bambu_target", None)
        restock = row.pop("bambu_restock", False)
        sku = row.get("bambu_sku")
        # "-" opts a product out of the shop; there is no variant to watch.
        if sku and sku != "-" and (target or restock):
            watch = watches.setdefault(
                sku,
                {
                    "id": len(watches) + 1,
                    "sku": sku,
                    "name": row["name"],
                    "target": None,
                    "restock": False,
                },
            )
            watch["restock"] |= restock
            watch["target"] = max(target or 0, watch["target"] or 0) or None
    tables.setdefault("shop_watches", list(watches.values()))


def restore_data(db, raw):
    with lock, reports.lock:
        directory()
        with tempfile.TemporaryDirectory(dir=root()) as staging:
            new = Path(staging) / "new"
            old = Path(staging) / "old"
            uploads = root() / "uploads"
            new.mkdir()
            with ZipFile(BytesIO(cipher().decrypt(raw))) as archive:
                obj = json.loads(archive.read("database.json"))
                check(obj)
                if obj["version"] < 6:
                    upgrade_watches(obj["tables"])
                # Backups made before job addresses were recorded only have
                # the printer's address at the time of the backup.
                hosts = {
                    p["id"]: p["host"].lower()
                    for p in obj["tables"].get("printers", [])
                    if p.get("connection") == "prusalink"
                }
                for job in obj["tables"].get("jobs", []):
                    job.setdefault("prusa_host", hosts.get(job["printer_id"]))
                for name in archive.namelist():
                    if not name.startswith("uploads/"):
                        continue
                    target = new / name[8:]
                    if not target.resolve().is_relative_to(new.resolve()):
                        raise ValueError()
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(name))
            save(db)
            previous: dict[str, tuple[int, bool]] = {}
            try:
                m.reserve_ids(db.connection())
                for t in reversed(Base.metadata.sorted_tables):
                    if t.name not in MIRRORED and t.name != m.IdFloor.__tablename__:
                        db.execute(t.delete())
                for t in tables():
                    # check() allows only tables in LATER to be missing.
                    rows = [decode(t, row) for row in obj["tables"].get(t.name, [])]
                    if t.name == "locations":
                        parents = [
                            (row["id"], row["parent_id"])
                            for row in rows
                            if row["parent_id"]
                        ]
                        for row in rows:
                            row["parent_id"] = None
                    if rows:
                        insert(db, t, rows)
                    if t.name == "locations":
                        for identifier, parent in parents:
                            db.execute(
                                t.update()
                                .where(t.c.id == identifier)
                                .values(parent_id=parent)
                            )
                if "printer_services" not in obj["tables"]:
                    for printer in db.scalars(
                        select(m.Printer).where(m.Printer.serviced_at.is_not(None))
                    ):
                        stamp = printer.serviced_at
                        db.add(
                            m.PrinterService(
                                id=printer.id,
                                printer_id=printer.id,
                                performed=stamp.replace(tzinfo=UTC).astimezone().date(),
                                confirmed_at=stamp,
                                notes="",
                            )
                        )
                    db.flush()
                if obj["version"] < 3:
                    # Backups before the drying log: fill in what the
                    # migration fills in.
                    drying.backfill(db)
                    db.flush()
                # Sequence changes outlive a rollback: set them only once every
                # table is in, from the rows actually stored.
                previous = sequences(db)
                if uploads.exists():
                    uploads.rename(old)
                new.rename(uploads)
                db.commit()
            except Exception:
                db.rollback()
                # Only sequences this restore moved; the rest are untouched.
                rewind(db, previous)
                if not new.exists():
                    uploads.rename(new)
                if old.exists():
                    old.rename(uploads)
                raise
            # Restore writes with core statements the ORM does not see.
            reports.changed(inventory=True)


def interval():
    return max(0, int(os.getenv("BACKUP_HOURS", "24")))


def scheduled(stop):
    while not stop.wait(10):
        try:
            if interval():
                with lock, Session(engine) as db:
                    files = sorted(directory().glob("spulenheld-*.shb"))
                    if db.scalar(
                        select(Base.metadata.tables["users"].c.id).limit(1)
                    ) and (
                        not files
                        or time.time() - files[-1].stat().st_mtime >= interval() * 3600
                    ):
                        name = save(db)
                        logger.info("Scheduled backup %s", name)
                        for path in sorted(directory().glob("spulenheld-*.shb"))[
                            : -max(2, int(os.getenv("BACKUP_KEEP", "14")))
                        ]:
                            path.unlink()
        except (OSError, SQLAlchemyError, HTTPException, ValueError):
            logger.warning("Scheduled backup failed")
        if stop.wait(290):
            return


@router.get("/backups")
def listing(user: Viewer):
    admin(user)
    return {
        "hours": interval(),
        "files": [
            {"name": p.name, "size": p.stat().st_size}
            for p in sorted(directory().glob("spulenheld-*.shb"), reverse=True)
        ],
    }


@router.post("/backups")
def create(user: Viewer, db: DB):
    admin(user)
    return {"name": save(db)}


@router.get("/backups/{name}")
def download(name: str, user: Viewer):
    admin(user)
    path = directory() / name
    if path not in directory().glob("spulenheld-*.shb") or path.is_symlink():
        raise HTTPException(404)
    return FileResponse(path, filename=name)


@router.post("/restore")
def restore(
    user: Viewer, db: DB, raw: bytes = Body(media_type="application/octet-stream")
):
    admin(user)
    try:
        restore_data(db, raw)
    except (BadZipFile, ValueError, TypeError, KeyError, InvalidToken, SQLAlchemyError):
        raise HTTPException(422, "invalid backup")
    return {"ok": True}
