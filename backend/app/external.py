"""Spool access for printers Spulenheld cannot reach itself (Klipper, OctoPrint).

Moonraker, Fluidd and the OctoPrint plugin talk to a spool manager over the
HTTP API v1 that Spoolman defined. This module serves the part of it they use
under /d/<code>/api/v1, one address per external printer. Like that API it has
no login (Moonraker cannot send credentials), so it only reads spools and books
usage; every other method is refused.

Usage arrives every few seconds in small amounts. Each call lowers the spool's
remaining weight at once; the event log gets one event per printer and spool
for a consumption phase (calls less than PHASE_SECONDS apart, same UTC hour).
Amounts below 0.01 g are carried over to the next call instead of being lost.

The protocol has no request ids: a client that resends a booking after a lost
answer books it twice. Answers are kept fast to make that unlikely.

Without a login the limits carry the weight: codes are checked for their
format before anything is stored, and calls, grams and new phases are limited
per code.
"""

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from math import floor, isfinite, pi

from fastapi import APIRouter, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m
from . import reports
from .db import engine
from .pricing import price_lock

logger = logging.getLogger(__name__)

PREFIX = "/d/{code}/api/v1"
CODE_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
CODE_LENGTH = 10
PHASE_SECONDS = 120
REFRESH_SECONDS = 30
MAX_BODY = 4096
# Sanity bound for parsing only: larger reports are clamped, never refused,
# because Moonraker resends a refused amount forever and keeps adding to it.
MAX_INPUT = 1e12
RATE_PER_SECOND = 10
READS_PER_SECOND = 20
GRAMS_PER_HOUR = 5000.0
PHASES_PER_HOUR = 120
RATE_KEYS = 4096
MAX_SPOOL_ID = 2**31 - 1
SOCKETS_PER_CODE = 8
SOCKETS_TOTAL = 32
FALLBACK_DIAMETER = 1.75
FALLBACK_DENSITY = 1.24
# Protocol level the clients check (Fluidd asks for >= 0.16), not our version.
PROTOCOL_VERSION = "0.22.1"

CODE_PATTERN = re.compile(f"[{CODE_ALPHABET}]{{{CODE_LENGTH}}}")
CODE_IN_PATH = re.compile(r"/d/[^/\s?]+")

router = APIRouter(prefix=PREFIX, include_in_schema=False)


class Refused(Exception):
    """An error answered as {"message": ...} like the API the clients expect."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def install(app: FastAPI) -> None:
    async def refused(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, Refused)
        return JSONResponse({"message": exc.message}, exc.status)

    app.add_exception_handler(Refused, refused)
    app.include_router(router)
    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(Redact())


class Redact(logging.Filter):
    """Mask printer addresses in server logs; they work like a password."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                CODE_IN_PATH.sub("/d/***", a) if isinstance(a, str) else a
                for a in record.args
            )
        return True


def now() -> float:
    """Wall clock for phases; replaced in tests."""
    return time.time()


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def well_formed(code: str) -> None:
    """Refuse impossible codes before they reach a limiter or the database."""
    if not CODE_PATTERN.fullmatch(code):
        raise Refused(404, "Unknown address")


def spool_number(spool_id: int) -> None:
    if not 1 <= spool_id <= MAX_SPOOL_ID:
        raise Refused(404, "Spool not found")


def printer_for(db: Session, code: str) -> m.Printer:
    p = db.scalar(select(m.Printer).filter_by(external_code=code))
    if p is None or p.connection != "external":
        raise Refused(404, "Unknown address")
    return p


def visible(spool: m.Spool | None) -> bool:
    return spool is not None and spool.status != "archived"


# --- usage -----------------------------------------------------------------


class Usage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    use_length: float | None = Field(
        default=None, gt=0, le=MAX_INPUT, allow_inf_nan=False
    )
    use_weight: float | None = Field(
        default=None, gt=0, le=MAX_INPUT, allow_inf_nan=False
    )

    @model_validator(mode="after")
    def one(self) -> "Usage":
        if (self.use_length is None) == (self.use_weight is None):
            raise ValueError("use_length or use_weight")
        return self


_warned: set[int] = set()


def filament_shape(product: m.Product) -> tuple[float, float]:
    """Diameter (mm) and density (g/cm³); unusable values fall back to PLA 1.75.

    A refused booking would make Moonraker resend it forever, so missing
    master data must never fail a call.
    """
    diameter, density = product.diameter, product.density
    fine_diameter = isfinite(diameter) and diameter > 0
    fine_density = isfinite(density) and density > 0
    if not (fine_diameter and fine_density) and product.id not in _warned:
        _warned.add(product.id)
        logger.warning("Filament %s has no usable diameter or density", product.id)
    return (
        diameter if fine_diameter else FALLBACK_DIAMETER,
        density if fine_density else FALLBACK_DENSITY,
    )


def grams_of(usage: Usage, product: m.Product) -> float:
    if usage.use_weight is not None:
        return usage.use_weight
    diameter, density = filament_shape(product)
    length = usage.use_length or 0.0
    return pi * (diameter / 2) ** 2 * length / 1000 * density


def length_mm(grams: float, product: m.Product) -> float:
    diameter, density = filament_shape(product)
    return grams / density * 1000 / (pi * (diameter / 2) ** 2)


class Rate:
    """At most `limit` (calls, or an amount such as grams) per `seconds` and key.

    Empty keys are dropped and the number of keys is capped, so made-up keys
    cannot grow memory.
    """

    def __init__(self, limit: float, seconds: float = 1.0):
        self.limit = limit
        self.seconds = seconds
        self.calls: dict[str, deque[tuple[float, float]]] = {}
        self.lock = threading.Lock()

    def allow(self, key: str, now: float, amount: float = 1.0) -> bool:
        with self.lock:
            calls = self.calls.get(key) or deque()
            while calls and now - calls[0][0] >= self.seconds:
                calls.popleft()
            if sum(a for _, a in calls) + amount > self.limit:
                self.keep(key, calls)
                return False
            calls.append((now, amount))
            self.keep(key, calls)
            return True

    def room(self, key: str, now: float) -> float:
        """What is left of the limit for this key right now."""
        with self.lock:
            calls = self.calls.get(key) or deque()
            while calls and now - calls[0][0] >= self.seconds:
                calls.popleft()
            self.keep(key, calls)
            return self.limit - sum(a for _, a in calls)

    def take(self, key: str, now: float, amount: float = 1.0) -> None:
        with self.lock:
            calls = self.calls.get(key) or deque()
            calls.append((now, amount))
            self.keep(key, calls)

    def keep(self, key: str, calls: deque[tuple[float, float]]) -> None:
        if calls:
            self.calls[key] = calls
        else:
            self.calls.pop(key, None)
        if len(self.calls) > RATE_KEYS:
            oldest = min(self.calls, key=lambda k: self.calls[k][-1][0])
            del self.calls[oldest]


rate = Rate(RATE_PER_SECOND)
reads = Rate(READS_PER_SECOND)
budget = Rate(GRAMS_PER_HOUR, 3600)
phases = Rate(PHASES_PER_HOUR, 3600)


def gate(limiter: Rate, code: str) -> None:
    well_formed(code)
    if not limiter.allow(code, time.monotonic()):
        raise Refused(429, "Too many requests")


class Refresh:
    """Raise the version counter at once, then at most every `seconds`.

    Web clients reload the inventory on every version change; bookings every
    five seconds would make them reload constantly. The first change shows at
    once, later ones in the window follow when it ends.
    """

    def __init__(self, seconds: float):
        self.seconds = seconds
        self.timer: threading.Timer | None = None
        self.pending = False
        self.lock = threading.Lock()

    def touch(self) -> None:
        with self.lock:
            if self.timer is not None:
                self.pending = True
                return
            self.timer = threading.Timer(self.seconds, self.fire)
            self.timer.daemon = True
            self.timer.start()
        reports.changed()

    def fire(self) -> None:
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
            self.timer = None
            pending, self.pending = self.pending, False
        if pending:
            reports.changed()


refresh = Refresh(REFRESH_SECONDS)


def phase_event(
    db: Session, p: m.Printer, spool: m.Spool, now: float
) -> m.Event | None:
    """The open phase event of this printer and spool, if it can continue.

    It continues while it is still the spool's newest event in the order the
    cost ledger walks (created, id), so a weighing or move in between keeps
    its place; while the last report is less than PHASE_SECONDS old (and the
    clock did not run backwards); and within the same UTC hour, so the ledger,
    which books an event on the day it started, gets the day right in every
    whole-hour time zone. Other spools of the same printer (tool changes) do
    not end it.
    """
    newest = db.scalar(
        select(m.Event)
        .filter_by(spool_id=spool.id)
        .order_by(m.Event.created.desc(), m.Event.id.desc())
        .limit(1)
    )
    if newest is None or newest.source != "external":
        return None
    data = newest.data if isinstance(newest.data, dict) else {}
    last, first = data.get("last"), data.get("first")
    if data.get("printer") != p.id:
        return None
    if not isinstance(last, int | float) or not isinstance(first, int | float):
        return None
    if not 0 <= now - last < PHASE_SECONDS or hour(first) != hour(now):
        return None
    return newest


def hour(moment: float) -> int:
    return int(moment // 3600)


# Grams below the 0.01 g resolution per (printer id, spool id); guarded by
# reports.lock and cleared when a printer is deleted.
carry: dict[tuple[int, int], float] = {}


def split(spool: m.Spool, exact: float) -> tuple[float, float]:
    """Grams to book now at 0.01 g resolution, and the rest to carry."""
    used = min(floor(exact * 100 + 1e-9) / 100, spool.remaining)
    if used >= spool.remaining:
        return used, 0.0
    return max(0.0, used), max(0.0, exact - used)


def book(
    db: Session,
    p: m.Printer,
    spool: m.Spool,
    used: float,
    now: float,
    event: m.Event | None,
) -> None:
    """Lower the remaining weight and extend or start the phase event."""
    spool.remaining = round(max(0.0, spool.remaining - used), 2)
    reports.settle(spool)
    if event is not None:
        event.data = {
            **event.data,
            "grams": round(event.data.get("grams", 0) + used, 2),
            "remaining": spool.remaining,
            "last": now,
        }
        return
    db.add(
        m.Event(
            spool_id=spool.id,
            kind="printed",
            source="external",
            data={
                "printer": p.id,
                "grams": used,
                "remaining": spool.remaining,
                "slot_id": spool.slot_id,
                "location_id": spool.location_id,
                **price_lock(db, spool),
                "first": now,
                "last": now,
            },
        )
    )


def use(code: str, spool_id: int, usage: Usage) -> dict:
    """Book one report; limits are checked before anything changes.

    A refused phase keeps the carried rest. Usage beyond the hourly budget is
    dropped with a 200 answer instead of refused, because Moonraker would
    resend the refused amount forever and keep adding to it.
    """
    with reports.lock, Session(engine) as db:
        p = printer_for(db, code)
        spool = db.get(m.Spool, spool_id)
        if spool is None or not visible(spool):
            raise Refused(404, "Spool not found")
        product = db.get(m.Product, spool.product_id)
        if product is None:
            raise Refused(404, "Spool not found")
        key, moment, clock = (p.id, spool.id), now(), time.monotonic()
        used, rest = split(spool, grams_of(usage, product) + carry.get(key, 0.0))
        event = phase_event(db, p, spool, moment) if used > 0 else None
        if used > 0 and event is None and phases.room(code, clock) < 1:
            raise Refused(429, "Too many consumption phases")
        allowed = max(0.0, floor(budget.room(code, clock) * 100) / 100)
        if used > allowed:
            logger.warning("External printer %s exceeded its hourly budget", p.id)
            used, rest = allowed, 0.0
        if rest > 0:
            carry[key] = rest
        else:
            carry.pop(key, None)
        if used > 0:
            if event is None:
                phases.take(code, clock)
            budget.take(code, clock, used)
            book(db, p, spool, used, moment, event)
            db.commit()
            refresh.touch()
        return present(db, [spool])[0]


def forget_printer(db: Session, p: m.Printer) -> None:
    """Detach a deleted printer from its bookings before its id is reused.

    SQLite may hand the id to a new printer; the history keeps the name.
    """
    for key in [k for k in carry if k[0] == p.id]:
        del carry[key]
    for e in db.scalars(select(m.Event).filter_by(source="external")):
        if isinstance(e.data, dict) and e.data.get("printer") == p.id:
            e.data = {**e.data, "printer": None, "printer_name": p.name}


async def limited_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and (not declared.isdigit() or int(declared) > MAX_BODY):
        raise Refused(413, "Request too large")
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise Refused(413, "Request too large")
    return body


@router.put("/spool/{spool_id}/use")
async def use_route(code: str, spool_id: int, request: Request) -> dict:
    gate(rate, code)
    spool_number(spool_id)
    raw = await limited_body(request)
    try:
        usage = Usage.model_validate_json(raw)
    except ValidationError:
        raise Refused(422, "Expected use_length or use_weight")
    return await run_in_threadpool(use, code, spool_id, usage)


# --- reading ---------------------------------------------------------------


def stamp(moment: datetime | None) -> str:
    """Naive UTC timestamps as ISO 8601 with Z."""
    return (moment or datetime(2000, 1, 1)).isoformat(timespec="seconds") + "Z"


def hexes(product: m.Product) -> list[str]:
    return [c.removeprefix("#")[:8].upper() for c in product.colors if c]


def filament(product: m.Product, brand: m.Brand | None, registered: str) -> dict:
    diameter, density = filament_shape(product)
    colors = hexes(product)
    name = " ".join(x for x in (product.name, product.color_name) if x)
    out: dict = {
        "id": product.id,
        "registered": registered,
        "name": name,
        "material": product.material,
        "density": density,
        "diameter": diameter,
        "extra": {},
    }
    if brand is not None:
        out["vendor"] = {
            "id": brand.id,
            "registered": registered,
            "name": brand.name,
            "empty_spool_weight": brand.tare,
            "extra": {},
        }
    if product.price is not None:
        out["price"] = product.price
    if colors:
        out["color_hex"] = colors[0]
    if len(colors) > 1:
        out["multi_color_hexes"] = ",".join(colors)
        out["multi_color_direction"] = "coaxial"
    if product.nozzle_min is not None:
        out["settings_extruder_temp"] = product.nozzle_min
    if product.bed_min is not None:
        out["settings_bed_temp"] = product.bed_min
    return out


def present(db: Session, spools: list[m.Spool]) -> list[dict]:
    """Spools in the shape the clients read; internal fields stay out.

    Notes, supplier, batch and tag identifiers are never returned. Spulenheld
    keeps no creation time, so the first event of a spool stands in for it.
    """
    ids = [s.id for s in spools]
    first: dict[int, datetime] = {
        sid: created
        for sid, created in db.execute(
            select(m.Event.spool_id, func.min(m.Event.created))
            .where(m.Event.spool_id.in_(ids))
            .group_by(m.Event.spool_id)
        ).tuples()
    }
    products = {
        p.id: p
        for p in db.scalars(
            select(m.Product).where(m.Product.id.in_({s.product_id for s in spools}))
        )
    }
    brand_ids = {p.brand_id for p in products.values()}
    brands = {
        b.id: b for b in db.scalars(select(m.Brand).where(m.Brand.id.in_(brand_ids)))
    }
    place_ids = {s.location_id for s in spools if s.location_id is not None}
    places = {
        loc.id: loc.name
        for loc in db.scalars(select(m.Location).where(m.Location.id.in_(place_ids)))
    }
    out = []
    for s in spools:
        product = products[s.product_id]
        registered = stamp(first.get(s.id))
        used = max(0.0, round(s.initial - s.remaining, 2))
        row: dict = {
            "id": s.id,
            "registered": registered,
            "filament": filament(product, brands.get(product.brand_id), registered),
            "initial_weight": s.initial,
            "spool_weight": s.tare,
            "remaining_weight": s.remaining,
            "used_weight": used,
            "remaining_length": round(length_mm(s.remaining, product), 1),
            "used_length": round(length_mm(used, product), 1),
            "archived": s.status == "archived",
            "extra": {},
        }
        if s.price is not None:
            row["price"] = s.price
        if s.location_id in places:
            row["location"] = places[s.location_id]
        out.append(row)
    return out


def read(code: str, spool_id: int | None, archived: bool) -> list[dict] | dict:
    with Session(engine) as db:
        printer_for(db, code)
        if spool_id is not None:
            spool = db.get(m.Spool, spool_id)
            if spool is None or not visible(spool):
                raise Refused(404, "Spool not found")
            return present(db, [spool])[0]
        query = select(m.Spool).order_by(m.Spool.id)
        if not archived:
            query = query.where(m.Spool.status != "archived")
        return present(db, list(db.scalars(query)))


@router.get("/spool")
async def spools(code: str, allow_archived: bool = False) -> list[dict] | dict:
    gate(reads, code)
    return await run_in_threadpool(read, code, None, allow_archived)


@router.get("/spool/{spool_id}")
async def spool(code: str, spool_id: int) -> list[dict] | dict:
    gate(reads, code)
    spool_number(spool_id)
    return await run_in_threadpool(read, code, spool_id, False)


def known(code: str) -> None:
    with Session(engine) as db:
        printer_for(db, code)


@router.get("/info")
async def info(code: str) -> dict:
    gate(reads, code)
    await run_in_threadpool(known, code)
    return {
        "version": PROTOCOL_VERSION,
        "debug_mode": False,
        "automatic_backups": False,
        "data_dir": "",
        "logs_dir": "",
        "backups_dir": "",
        "db_type": "sqlite",
        "git_commit": "",
        "build_date": stamp(None),
    }


@router.get("/setting/currency")
async def currency(code: str) -> dict:
    gate(reads, code)
    await run_in_threadpool(known, code)
    # Setting values are JSON-encoded strings; clients strip the quotes.
    return {"value": json.dumps("EUR"), "is_set": True, "type": "string"}


@router.api_route("/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def other(code: str, rest: str, request: Request) -> None:
    if request.method == "GET":
        raise Refused(404, "Not found")
    raise Refused(405, "Read-only apart from booking usage")


# --- change events ---------------------------------------------------------


class Sockets:
    """Counts open WebSocket connections per code and in total."""

    def __init__(self) -> None:
        self.open: dict[str, int] = defaultdict(int)
        self.lock = threading.Lock()

    def enter(self, code: str) -> bool:
        with self.lock:
            if (
                self.open[code] >= SOCKETS_PER_CODE
                or sum(self.open.values()) >= SOCKETS_TOTAL
            ):
                return False
            self.open[code] += 1
            return True

    def leave(self, code: str) -> None:
        with self.lock:
            self.open[code] -= 1
            if self.open[code] <= 0:
                del self.open[code]


sockets = Sockets()


def state(code: str) -> dict[int, dict] | None:
    """Visible spools by id, or None once the address is gone."""
    with Session(engine) as db:
        try:
            printer_for(db, code)
        except Refused:
            return None
        rows = list(db.scalars(select(m.Spool).where(m.Spool.status != "archived")))
        return {row["id"]: row for row in present(db, rows)}


def changes(before: dict[int, dict], after: dict[int, dict]) -> list[dict]:
    moment = stamp(m.utcnow())

    def message(kind: str, row: dict) -> dict:
        return {"type": kind, "resource": "spool", "date": moment, "payload": row}

    return (
        [
            message("updated", r)
            for i, r in after.items()
            if i in before and before[i] != r
        ]
        + [message("added", r) for i, r in after.items() if i not in before]
        + [message("deleted", r) for i, r in before.items() if i not in after]
    )


async def watch(ws: WebSocket, code: str) -> None:
    """Send spool changes after each version change.

    Uvicorn pings the peer on its own (ws_ping_interval), which also closes
    dead connections; Moonraker counts as connected while this socket is open.
    """
    if not CODE_PATTERN.fullmatch(code):
        await ws.close(code=1008)
        return
    # Admission first, so refused attempts never load the inventory.
    if not reads.allow(code, time.monotonic()) or not sockets.enter(code):
        await ws.close(code=1013)
        return
    try:
        # Read the counter first: a change during the snapshot is sent next round.
        # Only inventory changes matter; printer telemetry leaves spools alone.
        seen = reports.stock
        known_state = await run_in_threadpool(state, code)
        if known_state is None:
            await ws.close(code=1008)
            return
        await ws.accept()
        while True:
            if reports.stock != seen:
                seen = reports.stock
                current = await run_in_threadpool(state, code)
                if current is None:
                    await ws.close(code=1008)
                    return
                for item in changes(known_state, current):
                    await ws.send_json(item)
                known_state = current
            try:
                # Clients send nothing we need; any frame type is ignored.
                message = await asyncio.wait_for(ws.receive(), timeout=1)
            except TimeoutError:
                continue
            if message["type"] == "websocket.disconnect":
                return
    except WebSocketDisconnect:
        pass
    finally:
        sockets.leave(code)


@router.websocket("/")
async def socket_all(ws: WebSocket, code: str) -> None:
    await watch(ws, code)


@router.websocket("/spool")
async def socket_spool(ws: WebSocket, code: str) -> None:
    await watch(ws, code)
