"""Book filament usage of finished prints from the slicing data on the printer.

Bambu printers provide the sliced 3MF over FTPS, Prusa printers the file
metadata over PrusaLink. The same data is read when a print starts to warn
about spools that hold too little filament. Nothing here ever controls the
printer.
"""

import ftplib
import logging
import posixpath
import re
import ssl
import tempfile
import threading
import time
import zipfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from math import dist
from xml.etree import ElementTree

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import costs, prusaclient, reports
from . import models as m
from . import schemas as s
from .auth import DB, Editor, Viewer
from .db import engine
from .pricing import price_lock

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Jobs"])
LIMIT = 300 * 1024 * 1024
METADATA = "Metadata/slice_info.config"


@dataclass(frozen=True)
class Target:
    host: str
    code: str
    certificate: bytes | None
    verify: bool
    port: int = 990


class ImplicitFTPS(ftplib.FTP_TLS):
    """Bambu printers speak FTPS with TLS from the first byte on port 990."""

    _sock = None

    def __init__(self, context: ssl.SSLContext, pin: Callable[[bytes], None]):
        super().__init__(context=context, timeout=15)
        self.pin = pin

    @property  # type: ignore[override]
    def sock(self):
        return self._sock

    @sock.setter
    def sock(self, value):
        if value is not None and not isinstance(value, ssl.SSLSocket):
            value = self.context.wrap_socket(value)
            try:
                self.pin(value.getpeercert(binary_form=True) or b"")
            except Exception:
                value.close()
                raise
        self._sock = value

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if getattr(self, "_prot_p", False):
            conn = self.context.wrap_socket(conn, session=self.sock.session)
        return conn, size


def download(target: Target, paths: list[str]):
    """Return the first readable file as a temporary file. Read-only: only RETR is used."""

    def pin(der: bytes):
        if target.verify and der != target.certificate:
            raise ssl.SSLError("Certificate mismatch")

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    ftp = ImplicitFTPS(context, pin)
    try:
        ftp.connect(target.host, target.port)
        ftp.login("bblp", target.code)
        ftp.prot_p()
        for path in paths:
            # The caller closes the returned file.
            out = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)  # noqa: SIM115

            def collect(chunk, out=out):
                if out.tell() + len(chunk) > LIMIT:
                    raise ValueError("File too large")
                out.write(chunk)

            try:
                ftp.retrbinary("RETR " + path, collect)
            except ftplib.error_perm:
                out.close()
                continue
            except BaseException:
                out.close()
                raise
            out.seek(0)
            return out
    finally:
        ftp.close()
    raise FileNotFoundError


def candidates(file: str, name: str) -> list[str]:
    paths = []
    if file.lower().endswith(".3mf"):
        paths += ["/" + file.lstrip("/"), "/cache/" + posixpath.basename(file)]
    if name:
        base = name if name.lower().endswith(".3mf") else name + ".gcode.3mf"
        paths += ["/cache/" + base, "/" + base]
        if not name.lower().endswith(".3mf"):
            paths += ["/cache/" + name + ".3mf", "/" + name + ".3mf"]
    unsafe = re.compile(r"[\x00-\x1f]|(^|/)\.\.(/|$)")
    return list(dict.fromkeys(p for p in paths if not unsafe.search(p)))


def plate_of(file: str) -> int | None:
    match = re.search(r"plate_(\d+)", file)
    return int(match.group(1)) if match else None


def color(value: str) -> str:
    value = value.strip().lstrip("#")
    return "#" + value[:6].upper() if re.fullmatch("[0-9a-fA-F]{6,8}", value) else ""


def filaments(archive, plate: int | None) -> list[dict]:
    """Filament type, color and grams of one plate from slice_info.config."""
    with zipfile.ZipFile(archive) as z:
        if z.getinfo(METADATA).file_size > 5 * 1024 * 1024:
            raise ValueError("Metadata too large")
        root = ElementTree.fromstring(z.read(METADATA))
    plates = root.findall("plate")

    def index(item):
        for meta in item.findall("metadata"):
            if meta.get("key") == "index":
                return reports.integer(meta.get("value"))
        return -1

    chosen = next((x for x in plates if plate and index(x) == plate), None)
    if chosen is None:
        used = [x for x in plates if x.findall("filament")]
        chosen = used[0] if len(used) == 1 or (used and plate is None) else None
    if chosen is None:
        raise ValueError("Plate not found")
    result = []
    for item in chosen.findall("filament"):
        grams = reports.number(item.get("used_g"))
        if grams is None or grams < 0:
            raise ValueError("Unreadable filament weight")
        if grams > 0:
            result.append(
                {
                    "type": (item.get("type") or "").strip(),
                    "color": color(item.get("color") or ""),
                    "grams": round(grams, 2),
                }
            )
    if not result:
        raise ValueError("No filament usage")
    return result


def allocate(found: list[dict] | None, seen: list[dict], scale: float):
    """Match sliced filaments to the slots used. Returns usage and whether it is complete."""
    if found is None:
        return [
            {"slot_id": e["slot_id"], "spool_id": e["spool_id"], "grams": None}
            for e in seen
        ], False
    usage = []
    complete = True
    free = list(seen)
    for item in found:
        grams = round(item["grams"] * scale, 2)
        match: dict | None
        if len(found) == 1 and len(seen) == 1:
            match = seen[0]
        else:
            same = [
                e
                for e in free
                if e.get("material", "").casefold() == item["type"].casefold()
            ]
            same.sort(
                key=lambda e: (
                    e.get("spool_id") is None,
                    dist(
                        reports.rgb(e.get("color") or "#808080"),
                        reports.rgb(item["color"] or "#808080"),
                    ),
                )
            )
            match = same[0] if same else None
        if match in free:
            free.remove(match)
        spool = match["spool_id"] if match else None
        complete &= spool is not None
        usage.append(
            {
                "slot_id": match["slot_id"] if match else None,
                "spool_id": spool,
                "grams": grams,
                "material": item["type"],
                "color": item["color"],
            }
        )
    return usage, complete


Reader = Callable[[str, str], list[dict]]


def reader(p: m.Printer, fetch) -> Reader | None:
    """Read the sliced filaments of a job's file and name, if the printer allows."""
    if p.connection == "prusalink":
        target = prusaclient.target_of(p)
        return lambda file, name: prusaclient.usage(target, file)
    if p.connection != "local" or not p.files:
        return None
    ftps = Target(
        p.host,
        p.cipher().decrypt(p.encrypted_code).decode(),
        p.certificate,
        p.verify,
    )

    def read(file: str, name: str) -> list[dict]:
        with fetch(ftps, candidates(file, name)) as archive:
            return filaments(archive, plate_of(file))

    return read


def checked(p: m.Printer | None) -> bool:
    """Printers whose slicing data is available while they print."""
    if p is None:
        return False
    return p.connection == "prusalink" or (p.connection == "local" and p.files)


def event(db, spool, kind, job, grams, user=None, source="auto_print"):
    db.add(
        m.Event(
            spool_id=spool.id,
            user_id=user,
            kind=kind,
            source=source,
            data={
                "job_id": job.id,
                "grams": grams,
                "remaining": spool.remaining,
                "slot_id": spool.slot_id,
                "location_id": spool.location_id,
                **price_lock(db, spool),
            },
        )
    )


def consume(spool, grams):
    spool.remaining = round(max(0.0, spool.remaining - grams), 2)


busy: set[int] = set()
busy_lock = threading.Lock()


def book(job_id: int, fetch=download) -> None:
    with busy_lock:
        if job_id in busy:
            return
        busy.add(job_id)
    try:
        run(job_id, fetch)
    except Exception:  # noqa: BLE001 - never retry a broken booking on every report
        logger.warning("Booking failed for job %s", job_id)
        review(job_id)
    finally:
        with busy_lock:
            busy.discard(job_id)


def review(job_id: int) -> None:
    with reports.lock, Session(engine) as db:
        job = db.get(m.Job, job_id)
        if job and job.booking == "pending":
            job.usage = [{**e, "grams": None} for e in job.seen]
            job.booking = "review"
            db.commit()
            reports.changed()


def run(job_id, fetch):
    with Session(engine) as db:
        job = db.get(m.Job, job_id)
        if not job or job.booking != "pending":
            return
        p = db.get(m.Printer, job.printer_id)
        if p is None:
            return
        seen = []
        for e in job.seen:
            slot = db.get(m.Slot, e["slot_id"])
            report: dict = (slot.report if slot else None) or {}
            seen.append(
                {
                    **e,
                    "material": report.get("material", ""),
                    "color": report.get("color", ""),
                }
            )
        # A pending job must never read a similarly named file on a new host.
        moved = job.prusa_host and (
            p.connection != "prusalink" or p.host.lower() != job.prusa_host
        )
        read = None if moved else reader(p, fetch)
        file, name = job.file, job.name
        scale = 1.0 if job.state == "finished" else job.progress / 100
    found = None
    if read and scale > 0:
        try:
            found = read(file, name)
        except Exception:  # noqa: BLE001 - the job stays open for manual review
            logger.info("No slicing data for job %s", job_id)
    usage, complete = allocate(found, seen, scale)
    with reports.lock, Session(engine) as db:
        job = db.get(m.Job, job_id)
        if not job or job.booking != "pending":
            return
        for entry in usage:
            spool = db.get(m.Spool, entry["spool_id"]) if entry["spool_id"] else None
            if spool and entry["grams"]:
                consume(spool, entry["grams"])
                event(db, spool, "printed", job, entry["grams"])
        job.usage = usage
        job.booking = "booked" if complete and found is not None else "review"
        db.commit()
        reports.changed()


def book_pending(pid: int) -> None:
    with Session(engine) as db:
        ids = list(
            db.scalars(select(m.Job.id).filter_by(printer_id=pid, booking="pending"))
        )
    for job_id in ids:
        threading.Thread(target=book, args=(job_id,), daemon=True).start()


# Filament check at print start

RETRY_SECONDS = 30
DEFAULT_RESERVE = (10, 10)  # percent, grams
RANK = {"short": 3, "backup": 2, "unknown": 1, "ok": 0}
checking: set[int] = set()


def check_pending(pid: int) -> list[int]:
    """Start one check per unchecked running job of a printer with slicing data."""
    with Session(engine) as db:
        p = db.get(m.Printer, pid)
        if not checked(p):
            return []
        running = db.scalars(select(m.Job).filter_by(printer_id=pid, state="running"))
        # Without a file or name there is nothing to download yet.
        ids = [
            job.id
            for job in running
            if job.check is None and (job.file or job.name != reports.UNNAMED)
        ]
    with busy_lock:
        ids = [job_id for job_id in ids if job_id not in checking]
    for job_id in ids:
        threading.Thread(target=check, args=(job_id,), daemon=True).start()
    return ids


def check(job_id: int, fetch=download, pause=time.sleep) -> None:
    with busy_lock:
        if job_id in checking:
            return
        checking.add(job_id)
    try:
        try:
            result = inspect(job_id, fetch, pause)
        except Exception:  # noqa: BLE001 - a failed check must not affect booking
            logger.warning("Filament check failed for job %s", job_id)
            result = {"status": "unknown", "reason": "error", "items": []}
        if result is not None:
            store(job_id, result)
    except Exception:  # noqa: BLE001 - keep the MQTT worker's thread pool clean
        logger.warning("Filament check result not saved for job %s", job_id)
    finally:
        with busy_lock:
            checking.discard(job_id)


def inspect(job_id: int, fetch, pause) -> dict | None:
    with Session(engine) as db:
        job = db.get(m.Job, job_id)
        if not job or job.state != "running" or job.check is not None:
            return None
        p = db.get(m.Printer, job.printer_id)
        if p is None or not checked(p):
            return None
        # Slots the printer already reported as active win ties between identical
        # filaments; allocate keeps this order for equal matches.
        active = {e["slot_id"] for e in job.seen}
        loaded = sorted(occupied(db, p.id), key=lambda e: e["slot_id"] not in active)
        rules = db.get(m.Limits, 1)
        reserve = (rules.reserve_pct, rules.reserve_grams) if rules else DEFAULT_RESERVE
        read = reader(p, fetch)
    if read is None:
        return None
    found = planned(job_id, read, pause)
    if found is None:
        return {"status": "unknown", "reason": "file", "items": []}
    return evaluate(found, loaded, *reserve)


def planned(job_id: int, read: Reader, pause) -> list[dict] | None:
    """Sliced filaments of the job. A file that is still being uploaded gets one retry.

    File and name are read before each attempt: early reports may not carry them yet.
    """
    for attempt in range(2):
        if attempt:
            pause(RETRY_SECONDS)
        with Session(engine) as db:
            job = db.get(m.Job, job_id)
            if job is None:
                return None
            file, name = job.file, job.name
        try:
            return read(file, name)
        except Exception:  # noqa: BLE001 - reported as an unknown check
            logger.info("No slicing data for the check of %s", name or file)
    return None


def occupied(db, pid: int) -> list[dict]:
    """Loaded AMS slots of a printer with their spool, if Spulenheld knows it."""
    rows = db.execute(
        select(m.Slot, m.Spool)
        .join(m.Ams)
        .outerjoin(m.Spool, m.Spool.slot_id == m.Slot.id)
        .where(m.Ams.printer_id == pid)
        .order_by(m.Ams.unit_index, m.Slot.slot_index)
    )
    loaded = []
    for slot, spool in rows:
        report = slot.report or {}
        if spool is None and not report:
            continue
        product = db.get(m.Product, spool.product_id) if spool else None
        loaded.append(
            {
                "slot_id": slot.id,
                "spool_id": spool.id if spool else None,
                "product_id": spool.product_id if spool else None,
                "remaining": spool.remaining if spool else None,
                "material": report.get("material")
                or (product.material if product else ""),
                "color": report.get("color")
                or (product.colors[0] if product and product.colors else ""),
            }
        )
    return loaded


def evaluate(found: list[dict], loaded: list[dict], pct: int, grams: int) -> dict:
    usage, _ = allocate(found, loaded, 1.0)
    slots = {e["slot_id"]: e for e in loaded}
    # A spool this print uses for another filament cannot also serve as a spare.
    taken = {use["slot_id"] for use in usage}
    spare = [e for e in loaded if e["slot_id"] not in taken]
    items = [judge(use, slots.get(use["slot_id"]), spare, pct, grams) for use in usage]
    status = max((i["state"] for i in items), key=RANK.__getitem__, default="unknown")
    result: dict = {"status": status, "items": items}
    if any(i["state"] == "unknown" for i in items):
        result["reason"] = "slot"
    return result


def judge(use: dict, entry: dict | None, spare: list[dict], pct: int, grams: int):
    need = use["grams"]
    needed = round(max(need * (1 + pct / 100), need + grams), 2)
    item = {
        "slot_id": use["slot_id"],
        "spool_id": use["spool_id"],
        "material": use["material"],
        "color": use["color"],
        "planned": need,
        "needed": needed,
        "remaining": entry["remaining"] if entry else None,
        "state": "unknown",
        "backup": [],
    }
    if entry is None or entry["spool_id"] is None:
        return item
    if entry["remaining"] >= needed:
        return {**item, "state": "ok"}
    # The AMS can continue with an identical spool when auto refill is on.
    spares = [
        e
        for e in spare
        if e["product_id"] == entry["product_id"]
        and e["spool_id"] not in (None, entry["spool_id"])
    ]
    total = entry["remaining"] + sum(e["remaining"] for e in spares)
    return {
        **item,
        "state": "backup" if spares and total >= needed else "short",
        "backup": [e["spool_id"] for e in spares],
    }


def store(job_id: int, result: dict) -> None:
    with reports.lock, Session(engine) as db:
        job = db.get(m.Job, job_id)
        if not job or job.state != "running" or job.check is not None:
            return
        job.check = result
        db.commit()
        reports.changed()
    # Imported here: notify depends on the printer module, which imports this one.
    from . import notify

    notify.wake()


def present(job, cost=None):
    return {
        "id": job.id,
        "printer_id": job.printer_id,
        "name": job.name,
        "state": job.state,
        "booking": job.booking,
        "progress": job.progress,
        "started": job.started,
        "ended": job.ended,
        "usage": job.usage,
        "check": job.check,
        "grams": round(sum(u.get("grams") or 0 for u in job.usage), 2),
        **(cost or {}),
    }


@router.get("/jobs")
def listing(db: DB, user: Viewer, printer_id: int | None = None, limit: int = 50):
    query = select(m.Job).order_by(m.Job.id.desc()).limit(max(1, min(limit, 500)))
    if printer_id:
        query = query.filter_by(printer_id=printer_id)
    jobs = list(db.scalars(query))
    prices = costs.job_costs(db, jobs)
    return [present(j, prices[j.id]) for j in jobs]


class Use(s.Input):
    spool_id: int = Field(gt=0)
    grams: float = Field(ge=0, le=100000)


class Correction(s.Input):
    usage: list[Use] = Field(max_length=32)


@router.put("/jobs/{job_id}")
def correct(job_id: int, body: Correction, db: DB, user: Editor):
    """Replace the booked usage. Only the difference to the earlier booking is applied."""
    with reports.lock:
        job = db.get(m.Job, job_id)
        if job is None:
            raise HTTPException(404)
        if job.state == "running" or job.booking == "pending":
            raise HTTPException(409)
        before: dict[int, float] = defaultdict(float)
        for entry in job.usage:
            if entry.get("spool_id"):
                before[entry["spool_id"]] += entry.get("grams") or 0
        after: dict[int, float] = defaultdict(float)
        for use in body.usage:
            after[use.spool_id] += use.grams
        slots = {e.get("spool_id"): e.get("slot_id") for e in job.usage}
        for spool_id in sorted(before.keys() | after.keys()):
            spool = db.get(m.Spool, spool_id)
            if spool is None:
                if spool_id in after:
                    raise HTTPException(404)
                continue
            delta = round(after[spool_id] - before[spool_id], 2)
            if delta:
                consume(spool, delta)
                event(db, spool, "corrected", job, after[spool_id], user.id, "manual")
        job.usage = [
            {"slot_id": slots.get(k), "spool_id": k, "grams": round(v, 2)}
            for k, v in after.items()
        ]
        job.booking = "booked"
        db.commit()
        reports.changed()
        return present(job, costs.job_costs(db, [job])[job.id])
