"""One report path for local and cloud connections.

Both transports hand raw MQTT payloads to receive(); parsing happens only in
reports.apply_report so local and cloud printers behave identically.
"""

import json
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from . import consumption, reports
from .db import engine
from .models import Printer

logger = logging.getLogger(__name__)


class Superseded(Exception):
    """The printer or account settings changed; the worker must stop.

    A private type, so real socket errors such as ConnectionAbortedError are
    never mistaken for it.
    """


MAX_PAYLOAD = 2_000_000
# Status request, not a control command: the printer answers with a full report.
PUSH = '{"pushing":{"sequence_id":"0","command":"pushall"}}'


def update(pid: int, revision: int, change: Callable[[Session, Printer], None]) -> None:
    """Apply a change to a printer unless its settings changed meanwhile."""
    with reports.lock, Session(engine) as db:
        p = db.get(Printer, pid)
        # Unconnected and external printers have no device link here: any
        # report is from a stale worker.
        if not p or p.revision != revision or p.connection not in ("local", "cloud"):
            raise Superseded()
        change(db, p)
        if db.dirty or db.new:
            db.commit()
            reports.changed()


def set_status(pid: int, revision: int, value: str) -> None:
    def save(db: Session, p: Printer) -> None:
        if p.status != value:
            p.status = value

    update(pid, revision, save)


def receive(pid: int, revision: int, raw: bytes, online: bool = False) -> None:
    """Parse one report. Malformed payloads are dropped without logging content."""
    if len(raw) > MAX_PAYLOAD:
        return
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        return
    if not isinstance(payload, dict):
        return

    def apply(db: Session, p: Printer) -> None:
        # apply_report commits or rolls back itself, so mark online afterwards.
        reports.apply_report(db, p, payload)
        if online and p.status != "online":
            p.status = "online"

    try:
        update(pid, revision, apply)
    except Superseded:
        raise
    except Exception:  # noqa: BLE001 - isolate device failures without logging secrets
        logger.warning("Rejected report for printer %s", pid)
        return
    data = payload.get("print")
    if isinstance(data, dict) and data.get("gcode_state"):
        consumption.book_pending(pid)
        consumption.check_pending(pid)
