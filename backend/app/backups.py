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

from . import reports
from .auth import DB, Viewer
from .db import Base, engine
from .printers import admin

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


def tables():
    return [t for t in Base.metadata.sorted_tables if t.name != "credentials"]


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
                json.dumps({"version": 1, "tables": data}, default=encode),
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
        value = row[c.name]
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
        row["status"] = "offline"
    return row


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
                if obj["version"] != 1 or not any(
                    u["role"] == "admin" for u in obj["tables"]["users"]
                ):
                    raise ValueError()
                for name in archive.namelist():
                    if not name.startswith("uploads/"):
                        continue
                    target = new / name[8:]
                    if not target.resolve().is_relative_to(new.resolve()):
                        raise ValueError()
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(name))
            save(db)
            try:
                for t in reversed(Base.metadata.sorted_tables):
                    db.execute(t.delete())
                for t in tables():
                    rows = [decode(t, row) for row in obj["tables"][t.name]]
                    if t.name == "locations":
                        parents = [
                            (row["id"], row["parent_id"])
                            for row in rows
                            if row["parent_id"]
                        ]
                        for row in rows:
                            row["parent_id"] = None
                    if rows:
                        db.execute(t.insert(), rows)
                    if t.name == "locations":
                        for identifier, parent in parents:
                            db.execute(
                                t.update()
                                .where(t.c.id == identifier)
                                .values(parent_id=parent)
                            )
                    if db.get_bind().dialect.name == "postgresql" and rows:
                        db.execute(
                            text(
                                "SELECT setval(pg_get_serial_sequence(:table,'id'), :value)"
                            ),
                            {"table": t.name, "value": max(row["id"] for row in rows)},
                        )
                if uploads.exists():
                    uploads.rename(old)
                new.rename(uploads)
                db.commit()
            except Exception:
                db.rollback()
                if not new.exists():
                    uploads.rename(new)
                if old.exists():
                    old.rename(uploads)
                raise
            reports.changed()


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
