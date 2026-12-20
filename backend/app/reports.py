"""Normalize only known AMS fields. A missing field is not an empty slot."""

import posixpath
import re
import threading
from math import dist, isfinite
from threading import RLock

from sqlalchemy import event, func, inspect, select
from sqlalchemy.orm import Session

from . import models as m
from .pricing import price_lock

lock = RLock()
version = 0  # any change: printer state, telemetry or stock
stock = 0  # changes beyond printer state: inventory, jobs ending, overview
_stock_committed = False
# Printers whose job was opened, closed or named since the last look (ingest).
job_events: set[int] = set()


def take_job_event(pid: int) -> bool:
    """Whether a job of this printer changed since the last call."""
    with lock:
        if pid in job_events:
            job_events.discard(pid)
            return True
        return False


# Printer state that changes with every report and touches no inventory.
TELEMETRY = (m.Ams, m.Slot, m.CloudAccount)
JOB_PROGRESS = {"progress", "seen", "file", "name", "task"}
PRINTER_STATE = {"status"}  # names, watts and connections are settings
# Guards both counters and the commit flag; never held while waiting on others.
_counter_lock = threading.Lock()


def changed(inventory: bool | None = None) -> None:
    """Tell clients about a commit.

    Whether the inventory changed is derived from what the commits since the
    last call wrote, unless a caller that bypasses the ORM (restore) says so.
    """
    global version, stock, _stock_committed
    with _counter_lock:
        version += 1
        if inventory or (inventory is None and _stock_committed):
            stock += 1
        _stock_committed = False


def counters() -> tuple[int, int]:
    """version and stock as one consistent pair."""
    with _counter_lock:
        return version, stock


def _only(obj, allowed: set[str]) -> bool:
    """Whether nothing but the allowed columns of a stored row changed."""
    return all(
        a.key in allowed or not a.history.has_changes() for a in inspect(obj).attrs
    )


def _telemetry(session: Session, obj) -> bool:
    if isinstance(obj, TELEMETRY):
        return True
    if isinstance(obj, m.Job):
        return obj in session.new or _only(obj, JOB_PROGRESS)
    if isinstance(obj, m.Printer):
        return (
            obj not in session.new
            and obj not in session.deleted
            and _only(obj, PRINTER_STATE)
        )
    return False


@event.listens_for(Session, "before_flush")
def _note_stock(session: Session, context, instances) -> None:
    touched = list(session.new) + list(session.deleted)
    touched += [o for o in session.dirty if session.is_modified(o)]
    if any(not _telemetry(session, o) for o in touched):
        session.info["stock"] = True


@event.listens_for(Session, "after_commit")
def _commit_stock(session: Session) -> None:
    global _stock_committed
    if session.info.pop("stock", False):
        with _counter_lock:
            _stock_committed = True


@event.listens_for(Session, "after_rollback")
def _drop_stock(session: Session) -> None:
    session.info.pop("stock", None)


def objects(items):
    return [v for v in items if isinstance(v, dict)] if isinstance(items, list) else []


def integer(value, default=-1):
    try:
        return int(str(value))
    except ValueError:
        return default


def number(value):
    try:
        n = float(str(value))
        return n if isfinite(n) and abs(n) < 10000 else None
    except ValueError:
        return None


def rgb(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def normalize(old, raw):
    if not raw or set(raw) == {"id"}:
        return {}
    data = old.copy()
    # Do not transfer a previous spool's weight estimate or tag to its successor.
    if "tray_uuid" in raw and str(raw["tray_uuid"]).upper().strip("0- ") != str(
        old.get("uuid", "")
    ).strip("0- "):
        for key in ("remain", "uid", "weight", "profile", "variant"):
            data.pop(key, None)
    fields = {
        "tray_type": "material",
        "tray_sub_brands": "variant",
        "tray_info_idx": "profile",
        "tray_uuid": "uuid",
        "tag_uid": "uid",
        "tray_color": "color",
        "remain": "remain",
        "tray_weight": "weight",
        "tray_diameter": "diameter",
        "nozzle_temp_min": "low",
        "nozzle_temp_max": "high",
    }
    for key, target in fields.items():
        if key not in raw or not isinstance(raw[key], (str, int, float)):
            continue
        value = str(raw[key]).strip()[:120]
        if target in ("uuid", "uid"):
            value = value.upper()
            if not value.strip("0- "):
                value = ""
        if target == "color":
            value = (
                "#" + value[:6].upper()
                if re.fullmatch("[a-fA-F0-9]{6}([a-fA-F0-9]{2})?", value)
                else ""
            )
        if target in ("weight", "remain", "low", "high", "diameter"):
            data[target] = number(value)
        else:
            data[target] = value
    if "tray_type" in raw and not data.get("material") and not data.get("uuid"):
        return {}
    return (
        data if data.get("material") or data.get("uuid") or data.get("profile") else {}
    )


def log(db, spool, kind, actor=None, source="auto_rfid", previous=None):
    db.add(
        m.Event(
            spool_id=spool.id,
            user_id=actor,
            kind=kind,
            source=source,
            data={
                "slot_id": spool.slot_id,
                "previous_slot": previous,
                "location_id": spool.location_id,
                "remaining": spool.remaining,
                **price_lock(db, spool),
            },
        )
    )


def detach(db, spool, actor=None, source=None):
    previous = spool.slot_id
    spool.slot_id = None
    spool.removed = True
    log(
        db,
        spool,
        "removed",
        actor,
        source or ("auto_rfid" if spool.tray_uuid else "auto_match"),
        previous=previous,
    )
    db.flush()


def attach(db, spool, slot, actor=None):
    old = spool.slot_id
    spool.slot_id = slot.id
    spool.location_id = None
    spool.removed = False
    spool.status = "active"
    log(
        db,
        spool,
        "loaded",
        actor,
        "auto_rfid" if slot.report.get("uuid") else "manual",
        old,
    )
    db.flush()


def settle(spool, returned: bool = False) -> None:
    """Mark a spool empty once usage took its last gram.

    Only a correction that returns filament (returned) puts an empty spool
    back in use; further usage keeps a spool the user marked empty by hand.
    """
    if spool.remaining <= 0 and spool.status in ("new", "active"):
        spool.status = "empty"
    elif returned and spool.remaining > 0 and spool.status == "empty":
        spool.status = "active"


def estimates(p, report: dict) -> bool:
    """Whether the AMS estimate of this tray sets the spool's remaining weight."""
    remain = report.get("remain")
    return bool(
        p.use_remain
        and report.get("uuid")
        and remain is not None
        and 0 <= remain <= 100
    )


def weigh(db, p, slot, spool):
    if estimates(p, slot.report):
        weight = round(spool.initial * slot.report["remain"] / 100, 2)
        if spool.remaining != weight:
            spool.remaining = weight
            settle(spool)
            log(db, spool, "estimated")


def reconcile(db, p, slot, old):
    report = slot.report
    uuid = report.get("uuid")
    current = db.scalar(select(m.Spool).filter_by(slot_id=slot.id))
    match = (
        db.scalar(select(m.Spool).where(func.upper(m.Spool.tray_uuid) == uuid))
        if uuid
        else None
    )
    if current and current != match:
        same = old.get("material") == report.get("material")
        if old.get("color") and report.get("color"):
            same = same and dist(rgb(old["color"]), rgb(report["color"])) < 65
        if not uuid and not old.get("uuid") and report and same:
            return
        detach(db, current)
    if match:
        if current != match:
            attach(db, match, slot)
        weigh(db, p, slot, match)


HT_UNITS = range(128, 136)  # AMS HT units report their own id, one slot each
NO_SLOT = 0xFF


def feeder(data: dict, ams: dict) -> tuple[bool, tuple[int, int] | None]:
    """Whether the report names the slot feeding the nozzle, and that slot.

    The slot is (unit index, slot index); external holders are units -1, -2.
    Dual-extruder printers (H2D) report the active extruder in bits 4-7 of
    device.extruder.state and its slot in snow as (unit id << 8) | slot.
    Single-extruder printers report ams.tray_now: unit * 4 + slot, an AMS HT
    id 128-135, 254 for the external holder and 255 for nothing loaded.
    """
    device = data.get("device")
    extruder = device.get("extruder") if isinstance(device, dict) else None
    if isinstance(extruder, dict):
        if not objects(extruder.get("info")):
            return False, None  # a delta; tray_now does not describe these printers
        state = integer(extruder.get("state"))
        current = state >> 4 & 0xF if state >= 0 else -1
        entry = next(
            (e for e in objects(extruder["info"]) if integer(e.get("id")) == current),
            None,
        )
        snow = integer(entry.get("snow")) if entry else -1
        if snow < 0:
            return False, None  # switching extruders or not decodable
        unit, slot = snow >> 8, snow & 0xFF
        if slot == NO_SLOT:
            return True, None
        if 0 <= unit < 128 and slot < 4:
            return True, (unit, slot)
        if unit in HT_UNITS:
            return True, (unit, 0)
        return False, None  # the external holder's code here is not known
    now = integer(ams.get("tray_now", data.get("tray_now")))
    if now < 0:
        return False, None
    if now in HT_UNITS:
        return True, (now, 0)
    if now < 128:
        return True, (now >> 2, now & 3)
    if 250 <= now <= 254:
        return True, (now - 255, 0)
    return True, None


def apply_report(db, p, payload):
    data = payload.get("print") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return
    ams = data.get("ams")
    if not isinstance(ams, dict):
        ams = {}
    units = objects(ams.get("ams"))
    for index, tray in enumerate(objects(data.get("vir_slot"))):
        units.append({"id": -1 - index, "tray": [dict(tray, id=0)], "kind": "external"})
    if isinstance(data.get("vt_tray"), dict) and not data.get("vir_slot"):
        units.append(
            {"id": -1, "tray": [dict(data["vt_tray"], id=0)], "kind": "external"}
        )
    known, feeding = feeder(data, ams)
    modified = track(db, p, data)
    if not units and not known:
        finish(db, modified)
        return
    for item in units:
        idx = integer(item.get("id"), -999)
        if not 0 <= idx <= 255 and not (
            -4 <= idx < 0 and item.get("kind") == "external"
        ):
            continue
        unit = db.scalar(select(m.Ams).filter_by(printer_id=p.id, unit_index=idx))
        if not unit:
            modified = True
            kind = (
                "external"
                if idx < 0
                else "AMS HT"
                if idx >= 128
                else "AMS lite"
                if p.model.upper().startswith("A1")
                else "AMS"
            )
            unit = m.Ams(printer_id=p.id, unit_index=idx, kind=kind)
            db.add(unit)
            db.flush()
        before = (unit.kind, unit.humidity, unit.temperature)
        info = item.get("info")
        try:
            code = (int(info, 16) if isinstance(info, str) else integer(info, 0)) & 15
            if idx >= 0:
                unit.kind = {1: "AMS", 2: "AMS lite", 3: "AMS 2 Pro", 4: "AMS HT"}.get(
                    code, unit.kind
                )
        except ValueError:
            pass
        if item.get("type") in ("AMS", "AMS HT", "AMS lite", "AMS 2 Pro"):
            unit.kind = item["type"]
        if "humidity" in item:
            unit.humidity = number(item["humidity"])
        if "temp" in item:
            unit.temperature = number(item["temp"])
        modified |= before != (unit.kind, unit.humidity, unit.temperature)
        for raw in objects(item.get("tray")):
            i = integer(raw.get("id"))
            if not 0 <= i <= 15:
                continue
            slot = db.scalar(select(m.Slot).filter_by(ams_id=unit.id, slot_index=i))
            if not slot:
                modified = True
                slot = m.Slot(ams_id=unit.id, slot_index=i, report={})
                db.add(slot)
                db.flush()
            old = slot.report
            slot.report = normalize(old, raw)
            if slot.report != old:
                modified = True
                reconcile(db, p, slot, old)
    if known:
        for s, u in db.execute(
            select(m.Slot, m.Ams).join(m.Ams).filter(m.Ams.printer_id == p.id)
        ):
            active = feeding == (u.unit_index, s.slot_index)
            if s.active != active:
                modified = True
                s.active = active
    modified |= observe(db, p)
    finish(db, modified)


def finish(db, modified):
    if modified:
        db.commit()
        changed()
    else:
        db.rollback()


RUNNING = {"PREPARE", "RUNNING", "PAUSE", "SLICING"}
DONE = {"FINISH": "finished", "FAILED": "failed", "IDLE": "failed"}
UNNAMED = "?"  # a job opened before the printer reported a file or name


def text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def close(job, state):
    job.state = state
    job.ended = m.utcnow()
    job.booking = "pending"


RESTART_DROP = 50  # progress points; prints only move forward


def another(job, task: str, file: str, percent: int) -> bool:
    """Whether a running report belongs to a new print, e.g. after a missed FINISH.

    Printers without a task id are told apart by the file and by progress that
    falls back. A file named while the job has not progressed yet only fills in
    the job, since printers may rename it during preparation.
    """
    if task and job.task:
        return task != job.task
    if job.progress <= 0:
        return False
    return bool(file and job.file and file != job.file) or (
        0 <= percent < job.progress - RESTART_DROP
    )


def track(db, p, data):
    """Open or close the printer's job from gcode_state. Deltas without it keep the job."""
    job = db.scalar(
        select(m.Job)
        .filter_by(printer_id=p.id, state="running")
        .order_by(m.Job.id.desc())
    )
    state = text(data.get("gcode_state"), 20).upper()
    task = next(
        (
            str(v)[:64]
            for v in (data.get("subtask_id"), data.get("task_id"))
            if isinstance(v, (str, int)) and str(v).strip("0 ")
        ),
        "",
    )
    file = text(data.get("gcode_file"), 300)
    name = text(data.get("subtask_name"), 200)
    percent = integer(data.get("mc_percent"))
    modified = created = False
    if state in RUNNING:
        if job and another(job, task, file, percent):
            close(job, "failed")
            job = None
            job_events.add(p.id)
        if not job:
            job = m.Job(
                printer_id=p.id,
                name=name or posixpath.basename(file) or UNNAMED,
                file=file,
                task=task,
                state="running",
                booking="open",
                seen=[],
                usage=[],
            )
            db.add(job)
            db.flush()
            modified = created = True
            job_events.add(p.id)
        elif (
            (file and not job.file)
            or (task and not job.task)
            or (name and job.name == UNNAMED)
        ):
            job.file = job.file or file
            job.task = job.task or task
            job.name = name if job.name == UNNAMED and name else job.name
            modified = True
            job_events.add(p.id)
    elif state in DONE and job:
        if state == "FINISH":
            job.progress = 100
        close(job, DONE[state])
        job_events.add(p.id)
        return True
    # A new print may still report the 100 % of the one before it.
    stale = created and percent == 100
    if job and 0 <= percent <= 100 and job.progress != percent and not stale:
        job.progress = percent
        modified = True
    return modified


def observe(db, p):
    """Remember which spools fed the running job."""
    job = db.scalar(select(m.Job).filter_by(printer_id=p.id, state="running"))
    if not job:
        return False
    rows = db.execute(
        select(m.Slot.id, m.Spool.id)
        .join(m.Ams)
        .outerjoin(m.Spool, m.Spool.slot_id == m.Slot.id)
        .where(m.Ams.printer_id == p.id, m.Slot.active.is_(True))
    )
    entries = [{"slot_id": slot, "spool_id": spool} for slot, spool in rows]
    new = [e for e in entries if e not in job.seen]
    if not new:
        return False
    # A spool assigned during the print replaces the unknown occupant of its slot.
    known = {e["slot_id"] for e in new if e["spool_id"] is not None}
    job.seen = [
        e for e in job.seen if e["spool_id"] is not None or e["slot_id"] not in known
    ] + new
    return True
