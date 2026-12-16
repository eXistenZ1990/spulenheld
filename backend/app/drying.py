"""Drying log and the time spools spend in humid air.

The notification loop samples where opened spools are (see `sample`) and adds
the elapsed time to every spool that is not in a dry place. A drying resets
that time. The "dry" warning compares it with a deadline per material.
"""

import datetime as dt
import logging
import os
import threading
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import Field, StringConstraints, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from . import models as m
from . import reports
from .auth import DB, Editor, Viewer
from .db import engine
from .printers import admin
from .schemas import Input

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Drying"])

# Shipped deadlines in days. PCTG is listed so it does not match PC.
DEFAULTS = {
    "PLA": 60,
    "PETG": 30,
    "PCTG": 30,
    "ABS": 30,
    "ASA": 30,
    "TPU": 10,
    "PA": 5,
    "PC": 5,
    "PVA": 3,
}
# Fallbacks while no Limits row exists yet; they match overview.Thresholds.
DEFAULT_HUMIDITY = 4
DEFAULT_DAYS = 30
HOURS_PER_DAY = 24
INACTIVE = ("archived", "empty")
MAX_LIMITS = 100

Material = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
]
Dryer = Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]


def deadline(material: str, table: dict[str, int], fallback: int) -> int:
    """Days for a material: the longest table entry it starts with wins."""
    key = material.strip().upper()
    best = max((name for name in table if key.startswith(name)), key=len, default="")
    return table[best] if best else fallback


def deadlines(db: Session) -> dict[str, int]:
    return {row.material: row.days for row in db.scalars(select(m.DryingLimit))}


def deadline_of(db: Session, spool: m.Spool) -> int:
    """The spool's deadline in days; 0 means no warning.

    The table is cached per session, since listings ask for every spool.
    """
    if "drying" not in db.info:
        rules = db.get(m.Limits, 1)
        db.info["drying"] = (deadlines(db), rules.days if rules else DEFAULT_DAYS)
    table, fallback = db.info["drying"]
    product = db.get(m.Product, spool.product_id)
    return deadline(product.material if product else "", table, fallback)


def humid(db: Session) -> list[int]:
    """Opened, active spools that are neither in a dry location nor a dry AMS."""
    rules = db.get(m.Limits, 1)
    limit = rules.humidity if rules else DEFAULT_HUMIDITY
    rows = db.execute(
        select(m.Spool.id, m.Location.dry, m.Ams.humidity)
        .outerjoin(m.Location, m.Location.id == m.Spool.location_id)
        .outerjoin(m.Slot, m.Slot.id == m.Spool.slot_id)
        .outerjoin(m.Ams, m.Ams.id == m.Slot.ams_id)
        .where(
            m.Spool.opened.is_not(None),
            m.Spool.status.not_in(INACTIVE),
            m.Spool.remaining > 0,
        )
    )
    return [
        sid for sid, dry, level in rows if not dry and (level is None or level >= limit)
    ]


def sample(db: Session, now: dt.datetime | None = None) -> None:
    """Add the time since the last sample to every spool in humid air."""
    now = now or m.utcnow()
    clock = db.get(m.DryingClock, 1)
    if clock is None:
        db.add(m.DryingClock(id=1, tick=now))
        db.commit()
        return
    hours = (now - clock.tick).total_seconds() / 3600
    # Move the tick only if no other process moved it since it was read, so
    # several application processes never count the same interval twice.
    moved = db.execute(
        update(m.DryingClock)
        .where(m.DryingClock.id == 1, m.DryingClock.tick == clock.tick)
        .values(tick=now)
    )
    if moved.rowcount != 1:  # type: ignore[attr-defined]
        db.rollback()
        return
    ids = humid(db) if hours > 0 else []
    if ids:
        db.execute(
            update(m.Spool)
            .where(m.Spool.id.in_(ids))
            .values(exposed_hours=m.Spool.exposed_hours + hours)
        )
    # A clock that moved backwards counts nothing but restarts from now.
    db.commit()


def interval() -> int:
    return max(0, int(os.getenv("DRYING_SECONDS", "60")))


def loop(stop: threading.Event) -> None:
    """Sample the time in air until stopped; errors only skip one pass."""
    while not stop.wait(interval()):
        try:
            # The shared write lock keeps SQLite from refusing concurrent writes.
            with reports.lock, Session(engine) as db:
                sample(db)
        except Exception:  # noqa: BLE001 - keep the loop alive
            logger.warning("Sampling the time in air failed")


def since(spool: m.Spool, now: dt.datetime | None = None) -> float:
    """Hours since max(opened, dried): the start value without samples."""
    start = max(filter(None, (spool.opened, spool.dried)), default=None)
    if start is None:
        return 0.0
    elapsed = (now or m.utcnow()) - dt.datetime.combine(start, dt.datetime.min.time())
    return max(0.0, elapsed.total_seconds() / 3600)


def newest(db: Session, spool_id: int) -> dt.date | None:
    return db.scalar(select(func.max(m.Drying.date)).filter_by(spool_id=spool_id))


def record(
    db: Session, spool: m.Spool, user_id: int | None, entry: dict, event: bool = True
) -> m.Drying:
    """Store a drying; the newest one resets the time in air."""
    latest = newest(db, spool.id)
    row = m.Drying(spool_id=spool.id, user_id=user_id, **entry)
    db.add(row)
    if latest is None or row.date >= latest:
        spool.dried = row.date
        spool.exposed_hours = 0.0
    if event:
        db.add(
            m.Event(
                spool_id=spool.id,
                user_id=user_id,
                kind="dried",
                source="manual",
                data={
                    "location_id": spool.location_id,
                    "remaining": spool.remaining,
                    "slot_id": spool.slot_id,
                    "status": spool.status,
                    "date": row.date.isoformat(),
                    "hours": row.hours,
                    "temp": row.temp,
                    "dryer": row.dryer,
                },
            )
        )
    return row


def edited(db: Session, spool: m.Spool, before: dict, user_id: int | None) -> None:
    """Apply drying rules after the spool form saved `spool`.

    `before` holds "opened" and "dried" as they were, empty for a new spool.
    A newer "dried" date counts as a drying without details. Both a drying
    and a spool opened now start with the time since max(opened, dried),
    as the form only knows days.
    """
    old = before.get("dried")
    newer = spool.dried is not None and (old is None or spool.dried > old)
    if newer:
        record(db, spool, user_id, {"date": spool.dried, "dryer": ""}, event=False)
    if newer or (spool.opened and before.get("opened") is None):
        spool.exposed_hours = since(spool)
    # A stale form (or a queued offline edit) must not move "dried" behind the
    # newest recorded drying, which it mirrors.
    latest = newest(db, spool.id)
    if latest and (spool.dried is None or spool.dried < latest):
        spool.dried = latest


def backfill(db: Session, now: dt.datetime | None = None) -> None:
    """Fill drying data of an inventory that predates the drying log.

    Used by restores of older backups: default deadlines, one drying per
    spool with a "dried" date, and the time since max(opened, dried) as time
    in air, so the first warning matches the old rule.
    """
    if db.scalar(select(func.count()).select_from(m.DryingLimit)) == 0:
        db.add_all(m.DryingLimit(material=k, days=v) for k, v in DEFAULTS.items())
    known = set(db.scalars(select(m.Drying.spool_id)))
    for spool in db.scalars(select(m.Spool)):
        if spool.dried and spool.id not in known:
            db.add(m.Drying(spool_id=spool.id, date=spool.dried, dryer=""))
        spool.exposed_hours = since(spool, now)


def view(db: Session, spool: m.Spool) -> dict:
    days = deadline_of(db, spool)
    return {
        "exposed_days": round(spool.exposed_hours / HOURS_PER_DAY, 1),
        "dry_limit_days": days or None,
    }


def due(db: Session, spool: m.Spool) -> bool:
    days = deadline_of(db, spool)
    return bool(spool.opened and days and spool.exposed_hours > days * HOURS_PER_DAY)


class DryingIn(Input):
    date: dt.date | None = None
    hours: float | None = Field(default=None, gt=0, le=72)
    temp: int | None = Field(default=None, ge=30, le=120)
    dryer: Dryer = ""

    @field_validator("date")
    @classmethod
    def past(cls, value: dt.date | None) -> dt.date | None:
        # One day of slack: browsers east of the server are already a day ahead.
        if value and value > dt.date.today() + dt.timedelta(days=1):
            raise ValueError("future")
        return value


class LimitIn(Input):
    material: Material
    days: int = Field(ge=0, le=3650)


class LimitsIn(Input):
    items: list[LimitIn] = Field(max_length=MAX_LIMITS)


def spool_or_404(db: Session, sid: int) -> m.Spool:
    spool = db.get(m.Spool, sid)
    if spool is None:
        raise HTTPException(404)
    return spool


@router.get("/spools/{sid}/dryings")
def history(sid: int, user: Viewer, db: DB):
    spool_or_404(db, sid)
    return list(
        db.scalars(
            select(m.Drying)
            .filter_by(spool_id=sid)
            .order_by(m.Drying.date.desc(), m.Drying.id.desc())
        )
    )


@router.post("/spools/{sid}/dryings", status_code=201)
def dry(sid: int, body: DryingIn, user: Editor, db: DB):
    with reports.lock:
        spool = spool_or_404(db, sid)
        entry = body.model_dump()
        entry["date"] = entry["date"] or dt.date.today()
        row = record(db, spool, user.id, entry)
        db.commit()
    reports.changed()
    return row


@router.delete("/dryings/{did}", status_code=204)
def remove(did: int, user: Editor, db: DB):
    with reports.lock:
        row = db.get(m.Drying, did)
        if row is None:
            raise HTTPException(404)
        spool = spool_or_404(db, row.spool_id)
        db.delete(row)
        db.flush()
        # The time in air that this drying reset cannot be restored.
        spool.dried = newest(db, spool.id)
        db.commit()
    reports.changed()


@router.get("/dryers")
def dryers(user: Viewer, db: DB):
    """Dryer names used before, for suggestions."""
    names = db.scalars(select(m.Drying.dryer).where(m.Drying.dryer != "").distinct())
    return sorted(names)


def listed(table: dict[str, int]) -> list[dict]:
    return [{"material": k, "days": v} for k, v in sorted(table.items())]


@router.get("/drying-limits")
def limits(user: Viewer, db: DB):
    return listed(deadlines(db))


@router.put("/drying-limits")
def replace(body: LimitsIn, user: Viewer, db: DB):
    admin(user)
    table = {item.material.upper(): item.days for item in body.items}
    if len(table) != len(body.items):
        raise HTTPException(422, "duplicate material")
    with reports.lock:
        db.execute(delete(m.DryingLimit))
        db.add_all(m.DryingLimit(material=k, days=v) for k, v in table.items())
        db.commit()
    reports.changed()
    return listed(table)
