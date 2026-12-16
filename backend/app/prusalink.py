"""Poll Prusa printers over PrusaLink and track their print jobs.

One worker per printer revision asks /api/v1/status (every 5 s while
printing, else every 30 s) and /api/v1/job while a job exists. Jobs are
opened and closed here; booking and the check at print start run in
consumption.py from the file metadata. Nothing here controls the printer.
"""

import http.client
import logging
import posixpath
import threading
import time
from collections.abc import Callable

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from . import consumption, reports
from . import models as m
from . import prusaclient as pc
from .db import engine
from .ingest import Superseded

logger = logging.getLogger(__name__)

ACTIVE = {"PRINTING", "PAUSED"}
ENDED = {"FINISHED": "finished", "STOPPED": "failed", "ERROR": "failed"}
BUSY_SECONDS = 5
IDLE_SECONDS = 30
MAX_DELAY = 300
# A print the printer stopped reporting for this long goes to review.
LOST_SECONDS = 1800
NETWORK = (OSError, ValueError, TypeError, http.client.HTTPException)

# Live view per printer: state, temperatures and file. Not persisted.
live: dict[int, dict] = {}
live_lock = threading.Lock()


def load(pid: int, revision: int) -> pc.Target:
    with Session(engine) as db:
        p = db.get(m.Printer, pid)
        if not p or p.revision != revision or p.connection != "prusalink":
            raise Superseded()
        return pc.target_of(p)


def update(pid: int, revision: int, change: Callable[[Session, m.Printer], None]):
    """Apply a change unless the printer's settings changed meanwhile.

    Queries inside the change autoflush, so pending changes are counted at
    flush time too; clients only refresh when something was written.
    """
    with reports.lock, Session(engine) as db:
        p = db.get(m.Printer, pid)
        if not p or p.revision != revision or p.connection != "prusalink":
            raise Superseded()
        flushed: list[bool] = []
        event.listen(db, "after_flush", lambda *args: flushed.append(True))
        change(db, p)
        if flushed or db.new or db.dirty or db.deleted:
            db.commit()
            reports.changed()


def job_id(status: dict) -> str:
    info = status.get("job")
    value = info.get("id") if isinstance(info, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return ""
    return str(value)


def poll(target: pc.Target) -> tuple[dict, dict | None]:
    status = pc.get(target, "/api/v1/status") or {}
    job = pc.get(target, "/api/v1/job") if job_id(status) else None
    return status, job


def lose(job: m.Job) -> None:
    """Close a job whose end was not seen; it is never booked on a guess."""
    job.state = "failed"
    job.ended = m.utcnow()
    job.booking = "review"
    job.usage = [{**e, "grams": None} for e in job.seen]


def lose_running(db: Session, pid: int) -> None:
    """Close the printer's running jobs for review, e.g. when its target changes."""
    for job in db.scalars(select(m.Job).filter_by(printer_id=pid, state="running")):
        lose(job)


def advance(job: m.Job, progress: float | None) -> bool:
    if progress is None or not 0 <= progress <= 100 or job.progress == int(progress):
        return False
    job.progress = int(progress)
    return True


def described(task: str, job: dict | None) -> tuple[str, str]:
    """File path and display name of the job, if the answer belongs to it."""
    if job is None or str(job.get("id")) != task:
        return "", ""
    shown = job.get("file")
    name = ""
    if isinstance(shown, dict):
        name = pc.text(shown.get("display_name")) or pc.text(shown.get("name"))
    return pc.file_path(shown), name


def open_job(db: Session, p: m.Printer, task: str, job: dict | None) -> m.Job:
    file, name = described(task, job)
    row = m.Job(
        printer_id=p.id,
        name=name or posixpath.basename(file) or reports.UNNAMED,
        file=file,
        task=task,
        prusa_host=p.host.lower(),
        state="running",
        booking="open",
        seen=[],
        usage=[],
    )
    db.add(row)
    db.flush()
    return row


def track(db: Session, p: m.Printer, status: dict, job: dict | None) -> None:
    printer = status.get("printer")
    state = (
        pc.text(printer.get("state"), 20).upper() if isinstance(printer, dict) else ""
    )
    task = job_id(status)
    info = status.get("job")
    progress = pc.number(info.get("progress")) if isinstance(info, dict) else None
    running = db.scalar(
        select(m.Job)
        .filter_by(printer_id=p.id, state="running")
        .order_by(m.Job.id.desc())
    )
    if running and task and running.task != task:
        lose(running)
        running = None
    if running and task and not running.file:
        # The first answer of /api/v1/job may have been missing.
        file, name = described(task, job)
        if file:
            running.file = file
            running.name = name or posixpath.basename(file)
    if state in ACTIVE and task:
        if running is None:
            known = db.scalar(
                select(m.Job.id).filter_by(
                    printer_id=p.id, prusa_host=p.host.lower(), task=task
                )
            )
            if known:
                return  # this print was already closed, for example as lost
            running = open_job(db, p, task, job)
        reports.observe(db, p)
        advance(running, progress)
    elif running and state in ENDED:
        if state == "FINISHED":
            running.progress = 100
        else:
            advance(running, progress)
        reports.close(running, ENDED[state])
    elif running and not task:
        lose(running)


def view(status: dict, job: dict | None) -> dict:
    printer = status.get("printer")
    printer = printer if isinstance(printer, dict) else {}
    file = job.get("file") if isinstance(job, dict) else None
    file = file if isinstance(file, dict) else {}
    info = status.get("job")
    info = info if isinstance(info, dict) else {}
    return {
        "state": pc.text(printer.get("state"), 20).upper(),
        "nozzle": pc.number(printer.get("temp_nozzle")),
        "bed": pc.number(printer.get("temp_bed")),
        "file": pc.text(file.get("display_name")) or pc.text(file.get("name")),
        "progress": pc.number(info.get("progress")),
    }


def publish(pid: int, shown: dict | None) -> None:
    """Keep the live view; clients refresh when the state or file changes."""
    with live_lock:
        before = live.get(pid)
        if shown is None:
            live.pop(pid, None)
        else:
            live[pid] = shown
    keys = ("state", "file")
    if (before is None) != (shown is None) or (
        before and shown and any(before[k] != shown[k] for k in keys)
    ):
        reports.changed()


def apply(pid: int, revision: int, status: dict, job: dict | None) -> bool:
    """Store one poll. Returns whether the printer is printing."""

    shown = view(status, job)

    def change(db: Session, p: m.Printer) -> None:
        if p.status != "online":
            p.status = "online"
        track(db, p, status, job)
        # Under the lock and after the revision check: a superseded worker
        # cannot bring back the live view of the previous settings.
        publish(pid, shown)

    update(pid, revision, change)
    consumption.book_pending(pid)
    consumption.check_pending(pid)
    return shown["state"] in ACTIVE


def offline(pid: int, revision: int, value: str, lost: bool = False) -> None:
    def change(db: Session, p: m.Printer) -> None:
        if p.status != value:
            p.status = value
        if lost:
            lose_running(db, p.id)
        publish(pid, None)

    update(pid, revision, change)


def worker(pid: int, revision: int, stop: threading.Event) -> None:
    delay = BUSY_SECONDS
    since: float | None = None
    while not stop.is_set():
        try:
            target = load(pid, revision)
            status, job = poll(target)
            printing = apply(pid, revision, status, job)
            continue_after = BUSY_SECONDS if printing else IDLE_SECONDS
            delay, since = BUSY_SECONDS, None
        except Superseded:
            return
        except Exception as error:  # noqa: BLE001 - isolate device failures without logging secrets
            refused = isinstance(error, pc.Unauthorized)
            if not refused and not isinstance(error, NETWORK):
                logger.warning("PrusaLink poll failed for printer %s", pid)
            since = since if since is not None else time.monotonic()
            # Prints the printer stops reporting go to review after a while,
            # also when it refuses the login.
            lost = time.monotonic() - since > LOST_SECONDS
            try:
                offline(pid, revision, "auth_error" if refused else "offline", lost)
            except Superseded:
                return
            if refused:
                # Rarely retried: new settings start a new worker at once, and
                # a printer restarting its web server may refuse for a moment.
                continue_after = MAX_DELAY
            else:
                continue_after, delay = delay, min(MAX_DELAY, delay * 2)
        if stop.wait(continue_after):
            return
