import asyncio
import hashlib
import os
import threading
import time
import uuid
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import external, prusaclient, prusalink
from . import models as m
from . import printersync as ps
from . import reports as r
from . import schemas as s
from .auth import DB, Editor, Viewer, credential
from .db import engine
from .maintenance import maintenance, ordered_services
from .transport import discover

router = APIRouter(tags=["Printers"])
# Serial placeholder of printers without a connection; never shown.
UNCONNECTED = "none-"
# Connections without a device link from Spulenheld: no serial, host or AMS.
UNLINKED = ("none", "external")
# Connections whose serial is a hidden placeholder.
PLACEHOLDER = (*UNLINKED, "prusalink")
PRUSA = "prusa-"
# Bambu connections; Prusa printers use PrusaLink instead.
BAMBU = ("local", "cloud")
HOST = r"^[a-zA-Z0-9._-]{0,253}(:[0-9]{1,5})?$"
REVISION_SPAN = 2_000_000_000


def fresh_revision() -> int:
    """Start token for a new printer row.

    SQLite may reuse a deleted printer's id; a stale worker of the old row
    must not match the new one, so revisions never restart at 1.
    """
    return time.time_ns() % REVISION_SPAN


def unique_tasks(tasks: list[str]) -> list[str]:
    if len(set(tasks)) != len(tasks) or any(
        "\n" in task or "\r" in task for task in tasks
    ):
        raise ValueError("Expected distinct single-line tasks")
    return tasks


Tasks = Annotated[list[s.Name], Field(max_length=100), AfterValidator(unique_tasks)]


class Settings(s.Input):
    name: s.Name
    model: s.Name
    connection: Literal["local", "cloud", "none", "external", "prusalink"] = "local"
    catalog_ref: str | None = Field(default=None, max_length=400)
    account_id: int | None = None
    host: str = Field(default="", pattern=HOST)
    # PrusaLink user for HTTP Digest; empty sends the code as X-Api-Key.
    login: str = Field(default="", pattern=r"^[^\x00-\x1f:]{0,64}$")
    serial: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{0,64}$")
    code: str = Field(default="", max_length=128)
    extruders: int = Field(default=1, ge=1, le=8)
    watts: int | None = Field(default=None, ge=0, le=5000)
    purchased: s.PastDate | None = None
    meter_hours: float | None = Field(default=None, ge=0, le=1000000)
    service_checklist: Tasks = Field(default_factory=list)
    service_days: int = Field(default=180, ge=1, le=36500)
    service_hours: int = Field(default=500, ge=1, le=1000000)
    verify: bool = True
    use_remain: bool = False
    files: bool = True
    reset: bool = False
    # The printer's revision when the form was opened; a newer one means
    # someone saved in between, and this edit would undo their changes.
    revision: int | None = None


def admin(user):
    if user.role != "admin":
        raise HTTPException(403)


def get(db, model, id):
    row = db.get(model, id)
    if row is None:
        raise HTTPException(404)
    return row


def cloud_state(db, p):
    if p.connection != "cloud" or not p.account_id:
        return None
    a = db.get(m.CloudAccount, p.account_id)
    if not a:
        return None
    return {"status": a.status, "message": a.message, "retry_at": a.retry_at}


def external_link(db: Session, p: m.Printer) -> dict:
    """Whether Moonraker holds a connection, and when the printer last booked."""
    last = db.scalar(
        select(func.max(m.Event.created)).where(
            m.Event.kind == "printed",
            m.Event.source == "external",
            m.Event.data["printer"].as_integer() == p.id,
        )
    )
    return {
        "connected": bool(
            p.external_code and external.sockets.open.get(p.external_code)
        ),
        "last": last.isoformat() if last else None,
        # The address printers reach; the browser's own may be localhost.
        "base": (os.getenv("PUBLIC_URL") or "").rstrip("/") or None,
    }


def catalog_model(db, p):
    """The matched catalog model; its ref keys the picture URL and cache."""
    found = ps.match(db, p)
    return {
        "catalog_id": found[0] if found else None,
        "catalog_model": found[1] if found else None,
    }


def snapshot(db, admin=False):
    printers = []
    for p in db.scalars(select(m.Printer).order_by(m.Printer.id)):
        units = []
        for u in db.scalars(
            select(m.Ams).filter_by(printer_id=p.id).order_by(m.Ams.unit_index)
        ):
            slots = []
            for slot in db.scalars(
                select(m.Slot).filter_by(ams_id=u.id).order_by(m.Slot.slot_index)
            ):
                spool = db.scalar(select(m.Spool.id).filter_by(slot_id=slot.id))
                slots.append(
                    {
                        "id": slot.id,
                        "index": slot.slot_index,
                        "active": slot.active,
                        "report": slot.report,
                        "spool": spool,
                    }
                )
            units.append(
                {
                    "id": u.id,
                    "index": u.unit_index,
                    "kind": u.kind,
                    "humidity": u.humidity,
                    "temp": u.temperature,
                    "slots": slots,
                }
            )
        printers.append(
            {
                "id": p.id,
                "revision": p.revision,
                "name": p.name,
                "host": p.host,
                "serial": "" if p.connection in PLACEHOLDER else p.serial,
                "login": (p.login or "") if admin else None,
                "live": prusalink.live.get(p.id)
                if p.connection == "prusalink"
                else None,
                # The address is not a secret, but only admins hand it out.
                "external_code": p.external_code if admin else None,
                "external_link": external_link(db, p)
                if admin and p.connection == "external"
                else None,
                "model": p.model,
                "catalog_ref": p.catalog_ref,
                **catalog_model(db, p),
                "extruders": p.extruders,
                "watts": p.watts,
                "purchased": p.purchased.isoformat() if p.purchased else None,
                "service_checklist": p.service_checklist,
                "service_days": p.service_days,
                "service_hours": p.service_hours,
                "status": p.status,
                "connection": p.connection,
                "account_id": p.account_id,
                "cloud": cloud_state(db, p),
                "verify": p.verify,
                "use_remain": p.use_remain,
                "files": p.files,
                "fingerprint": hashlib.sha256(p.certificate).hexdigest()
                if p.certificate
                else None,
                "units": units,
            }
        )
    return {
        "printers": printers,
        "removed": list(db.scalars(select(m.Spool.id).filter_by(removed=True))),
        "discovery": os.getenv("DISCOVERY") == "1",
    }


@router.get("/printers")
def listing(db: DB, user: Viewer):
    return snapshot(db, user.role == "admin")


@router.get("/discovery")
def scan(user: Viewer):
    admin(user)
    try:
        return discover()
    except OSError:
        raise HTTPException(503)


@router.post("/printers", status_code=201)
def create(body: Settings, db: DB, user: Viewer):
    return configure(body, db, user, None)


@router.put("/printers/{pid}")
def edit(pid: int, body: Settings, db: DB, user: Viewer):
    return configure(body, db, user, pid)


def configure(body, db, user, pid):
    admin(user)
    with r.lock:
        p = (
            get(db, m.Printer, pid)
            if pid
            else m.Printer(revision=fresh_revision(), firmware="")
        )
        if pid and body.revision is not None and body.revision != p.revision:
            raise HTTPException(409, "conflict_changed")
        unconnected = bool(pid) and p.connection in PLACEHOLDER
        was = p.connection if pid else None
        if was == "prusalink" and (
            body.connection != "prusalink"
            or p.host != body.host
            or (p.login or "") != body.login
        ):
            # Another target cannot report the end of these prints.
            prusalink.lose_running(db, p.id)
        if pid and p.connection == "prusalink" and body.connection != "prusalink":
            leave_prusalink(db, p, body)
        if body.connection in UNLINKED:
            unconnected_settings(body, p, pid)
        elif body.connection == "prusalink":
            prusalink_settings(body, p, pid)
        elif pid and not unconnected and p.serial != body.serial:
            raise HTTPException(409)
        elif not body.serial:
            raise HTTPException(422)
        connectable(db, body)
        if body.connection == "cloud":
            cloud_settings(body, db)
        elif body.connection == "local":
            local_settings(body, p, pid and not unconnected)
        if body.reset or body.connection != (p.connection or "local"):
            p.certificate = None
        if body.connection != "prusalink":
            body.login = ""
        # An omitted reading preserves the meter timestamp across unrelated edits.
        optional = {
            "service_checklist",
            "purchased",
            "meter_hours",
            "service_days",
            "service_hours",
        }
        omitted = optional - body.model_fields_set
        if "meter_hours" in body.model_fields_set:
            p.meter_at = m.utcnow() if body.meter_hours is not None else None
        for key, value in body.model_dump(
            exclude={"code", "reset", "revision"} | omitted
        ).items():
            setattr(p, key, value)
        p.login = body.login or None
        try:
            # Cloud keeps no code; leaving PrusaLink drops its password.
            dropped = was == "prusalink" and body.connection != "prusalink"
            if body.code or not pid or body.connection == "cloud" or dropped:
                p.set_code(
                    body.code if body.connection in ("local", "prusalink") else ""
                )
        except ValueError:
            raise HTTPException(503, "SECRET_KEY")
        if body.connection != "external":
            p.external_code = None
        elif not p.external_code:
            p.external_code = external.new_code()
        p.revision += 1
        p.status = "offline"
        db.add(p)
        db.flush()
        if body.connection == "prusalink":
            ensure_slot(db, p)
        db.commit()
        # The old live view belongs to the previous settings.
        prusalink.publish(p.id, None)
        r.changed()
        return {"id": p.id}


def unconnected_settings(body, p, pid):
    """Without a device link only name and model count; status stays offline.

    External printers book usage through their own address (external.py) and
    have no device link either. Connected printers cannot drop their
    connection: their AMS units and loaded spools would be left without a source.
    """
    if pid and p.connection not in PLACEHOLDER:
        raise HTTPException(409)
    keep = pid and p.serial.startswith(UNCONNECTED)
    body.serial = p.serial if keep else UNCONNECTED + uuid.uuid4().hex[:16]
    body.account_id = None
    body.host, body.code = "", ""
    body.verify, body.files, body.use_remain, body.reset = False, False, False, False


def connectable(db, body):
    """Each vendor connects over its own protocol; others stay unlinked."""
    if body.connection in UNLINKED or not body.catalog_ref:
        return
    entry = db.scalar(select(m.PrinterModel).filter_by(ref=body.catalog_ref))
    if entry is None:
        return
    protocol = ps.PROTOCOLS.get(entry.vendor) if entry.connectable else None
    wanted = "prusalink" if body.connection == "prusalink" else "bambu"
    if protocol != wanted:
        raise HTTPException(422, "catalog_not_connectable")


def prusalink_settings(body, p, pid):
    """PrusaLink needs an address; a new or changed target needs the code.

    Bambu printers cannot switch to PrusaLink: their AMS units would lose
    their source. The serial stays a hidden placeholder.
    """
    if pid and p.connection in BAMBU:
        raise HTTPException(409)
    if not body.host:
        raise HTTPException(422)
    moved = (
        not pid
        or p.connection != "prusalink"
        or p.host != body.host
        or (p.login or "") != body.login
    )
    if moved and not body.code:
        raise HTTPException(422)
    keep = pid and p.serial.startswith(PRUSA)
    body.serial = p.serial if keep else PRUSA + uuid.uuid4().hex[:16]
    body.account_id = None
    body.verify, body.files, body.use_remain, body.reset = False, False, False, False


def prusa_unit(db, p):
    return db.scalar(select(m.Ams).filter_by(printer_id=p.id, kind="prusa"))


def ensure_slot(db, p):
    """A Prusa printer holds one spool: one unit with one slot."""
    if prusa_unit(db, p):
        return
    unit = m.Ams(printer_id=p.id, kind="prusa", unit_index=0)
    db.add(unit)
    db.flush()
    db.add(m.Slot(ams_id=unit.id, slot_index=0, report={}, active=True))
    db.flush()


def leave_prusalink(db, p, body):
    """Only an empty Prusa printer can change its connection, and not to Bambu."""
    if body.connection in BAMBU:
        raise HTTPException(409)
    unit = prusa_unit(db, p)
    if unit is None:
        return
    slots = list(db.scalars(select(m.Slot).filter_by(ams_id=unit.id)))
    if any(db.scalar(select(m.Spool.id).filter_by(slot_id=x.id)) for x in slots):
        raise HTTPException(409, "slot_occupied")
    for slot in slots:
        db.delete(slot)
    db.flush()
    db.delete(unit)
    db.flush()
    p.connection = body.connection


def local_settings(body, p, pid):
    """Local mode needs an address; a new or changed target needs the code."""
    body.account_id = None
    # MQTT and FTPS use fixed ports: a port belongs to PrusaLink addresses only.
    if not body.host or ":" in body.host:
        raise HTTPException(422)
    if (
        not pid
        or p.connection != "local"
        or p.serial != body.serial
        or p.host != body.host
        or body.reset
        or (p.verify and not body.verify)
    ) and not body.code:
        raise HTTPException(422)


def cloud_settings(body, db):
    """Cloud mode is read-only over the account: no LAN address, code or FTPS."""
    if not body.account_id or not db.get(m.CloudAccount, body.account_id):
        raise HTTPException(422)
    body.host, body.code, body.files, body.verify, body.reset = (
        "",
        "",
        False,
        False,
        False,
    )


class Probe(s.Input):
    host: str = Field(pattern=HOST, min_length=1)
    login: str = Field(default="", pattern=r"^[^\x00-\x1f:]{0,64}$")
    code: str = Field(default="", max_length=128)
    printer_id: int | None = None


@router.post("/printers/probe")
def probe(body: Probe, db: DB, user: Viewer):
    """Test a PrusaLink address: only reads version and info, never controls."""
    admin(user)
    secret = body.code
    if not secret and body.printer_id:
        p = get(db, m.Printer, body.printer_id)
        # The stored secret only goes to its own address and login: an emptied
        # user would send a Digest password as a plain-text API key.
        if (
            p.connection != "prusalink"
            or p.host != body.host
            or (p.login or "") != body.login
        ):
            raise HTTPException(422)
        secret = prusaclient.target_of(p).secret
    if not secret:
        raise HTTPException(422)
    target = prusaclient.Target(body.host, body.login, secret)
    try:
        return {"ok": True, **prusaclient.identify(target)}
    except prusaclient.Unauthorized:
        return {"ok": False, "reason": "auth"}
    except Exception:  # noqa: BLE001 - any failure means the printer is unreachable
        return {"ok": False, "reason": "unreachable"}


@router.post("/printers/{pid}/address")
def new_address(pid: int, db: DB, user: Viewer):
    """Replace the address of an external printer; the old one stops working."""
    admin(user)
    with r.lock:
        p = get(db, m.Printer, pid)
        if p.connection != "external":
            raise HTTPException(409)
        p.external_code = external.new_code()
        db.commit()
        r.changed()
        return {"external_code": p.external_code}


def snapshot_tasks(tasks: list[str], completed: list[str]) -> list[dict]:
    checked = set(completed)
    if not checked.issubset(tasks):
        raise HTTPException(409, "conflict_service_checklist")
    return [{"task": task, "done": task in checked} for task in tasks]


class ServiceInput(s.Input):
    completed: Tasks = Field(default_factory=list)
    performed: date | None = None
    hours: float | None = Field(default=None, ge=0, le=10000000)
    notes: str = Field(default="", max_length=5000)


class ServiceSnapshot(s.Input):
    """An entry as the edit form showed it."""

    performed: date
    hours: float | None
    notes: str
    checklist: list[dict] = Field(default_factory=list, max_length=100)


class ServiceEdit(ServiceInput):
    # A different stored entry means someone saved in between.
    expected: ServiceSnapshot | None = None


def validate_service(data: ServiceInput, printer: m.Printer, total: float) -> None:
    if data.performed and (
        data.performed > date.today()
        or (printer.purchased and data.performed < printer.purchased)
    ):
        raise HTTPException(422, "conflict_service_date")
    if data.hours is not None and data.hours > total:
        raise HTTPException(422, "conflict_service_hours")


@router.get("/printers/{pid}/maintenance")
def service_history(pid: int, db: DB, user: Viewer):
    get(db, m.Printer, pid)
    return [
        {
            "id": row.id,
            "performed": row.performed,
            "hours": row.hours,
            "notes": row.notes,
            "checklist": row.checklist,
        }
        for row in db.scalars(
            ordered_services().where(m.PrinterService.printer_id == pid)
        )
    ]


@router.post("/printers/{pid}/maintenance")
def record_maintenance(
    pid: int, db: DB, user: Editor, body: ServiceInput | None = None
):
    with r.lock:
        printer = get(db, m.Printer, pid)
        data = body or ServiceInput()
        total = maintenance(db, pid)[0]["total_hours"]
        if (data.performed is None) != (data.hours is None):
            raise HTTPException(422)
        validate_service(data, printer, total)
        entry = m.PrinterService(
            printer_id=pid,
            performed=data.performed or date.today(),
            hours=total if data.hours is None else data.hours,
            confirmed_at=None if data.performed else m.utcnow(),
            notes=data.notes.strip(),
            checklist=snapshot_tasks(printer.service_checklist, data.completed),
        )
        db.add(entry)
        db.commit()
        r.changed()
        return {"id": entry.id}


def service_entry(db: Session, pid: int, entry_id: int) -> m.PrinterService:
    entry = get(db, m.PrinterService, entry_id)
    if entry.printer_id != pid:
        raise HTTPException(404)
    return entry


@router.put("/printers/{pid}/maintenance/{entry_id}")
def edit_service(pid: int, entry_id: int, body: ServiceEdit, db: DB, user: Editor):
    with r.lock:
        entry = service_entry(db, pid, entry_id)
        seen = body.expected
        if seen and (seen.performed, seen.hours, seen.notes, seen.checklist) != (
            entry.performed,
            entry.hours,
            entry.notes,
            entry.checklist,
        ):
            raise HTTPException(409, "conflict_changed")
        if (
            body.performed is None
            or "hours" not in body.model_fields_set
            or "notes" not in body.model_fields_set
        ):
            raise HTTPException(422)
        # Preserve exact confirmation times and unknown legacy readings on note edits.
        if (entry.performed, entry.hours) != (body.performed, body.hours):
            if body.hours is None:
                raise HTTPException(422, "conflict_service_reading")
            validate_service(
                body, get(db, m.Printer, pid), maintenance(db, pid)[0]["total_hours"]
            )
            entry.performed = body.performed
            entry.hours = body.hours
            entry.confirmed_at = None
        if "completed" in body.model_fields_set:
            # Corrections use the original tasks even if the printer has changed.
            entry.checklist = snapshot_tasks(
                [item["task"] for item in entry.checklist], body.completed
            )
        entry.notes = body.notes.strip()
        db.commit()
        r.changed()
        return {"id": entry.id}


@router.delete("/printers/{pid}/maintenance/{entry_id}", status_code=204)
def delete_service(pid: int, entry_id: int, db: DB, user: Editor):
    with r.lock:
        entry = service_entry(db, pid, entry_id)
        db.delete(entry)
        db.commit()
        r.changed()


@router.delete("/printers/{pid}", status_code=204)
def delete(pid: int, db: DB, user: Viewer):
    admin(user)
    with r.lock:
        p = get(db, m.Printer, pid)
        for job in db.scalars(select(m.Job).filter_by(printer_id=pid)):
            db.delete(job)
        for u in db.scalars(select(m.Ams).filter_by(printer_id=pid)):
            for slot in db.scalars(select(m.Slot).filter_by(ams_id=u.id)):
                spool = db.scalar(select(m.Spool).filter_by(slot_id=slot.id))
                if spool:
                    r.detach(db, spool)
                db.delete(slot)
            db.flush()
            db.delete(u)
        external.forget_printer(db, p)
        db.flush()
        db.delete(p)
        db.commit()
        prusalink.publish(pid, None)
        r.changed()


class Assignment(s.Input):
    spool_id: int | None = None
    uuid: str | None = None


def create_rfid(db, report):
    brand = db.scalar(select(m.Brand).filter_by(name="Bambu Lab"))
    if not brand:
        brand = m.Brand(name="Bambu Lab", tare=250, website="")
        db.add(brand)
        db.flush()
    material = report.get("material") or "Bambu"
    colors = [report.get("color") or "#808080"]
    profile = report.get("profile") or None
    product = next(
        (
            x
            for x in db.scalars(
                select(m.Product).filter_by(
                    brand_id=brand.id, material=material, tray_info_idx=profile
                )
            )
            if x.colors == colors
        ),
        None,
    )
    if not product:
        diameter = report.get("diameter")
        values = s.Product(
            brand_id=brand.id,
            name=report.get("variant") or profile or material,
            material=material,
            colors=colors,
            tray_info_idx=profile,
            diameter=diameter if diameter in (1.75, 2.85) else 1.75,
        )
        product = m.Product(**values.model_dump())
        db.add(product)
        db.flush()
    weight = report.get("weight") or 1000
    if weight <= 0:
        weight = 1000
    # Start from the level the AMS measured; it reports -1 when it cannot.
    remain = report.get("remain")
    level = remain / 100 if remain is not None and 0 <= remain <= 100 else 1
    spool_values = s.Spool(
        product_id=product.id,
        remaining=round(weight * level, 2),
        initial=weight,
        tare=brand.tare,
        tray_uuid=report["uuid"],
        tag_uid=report.get("uid") or None,
    )
    spool = m.Spool(**spool_values.model_dump())
    db.add(spool)
    db.flush()
    return spool


def link(db, spool, report):
    """Give an existing spool the tag of the tray it was put into."""
    tag = report["uuid"]
    owner = db.scalar(select(m.Spool).where(func.upper(m.Spool.tray_uuid) == tag))
    if (owner and owner.id != spool.id) or (
        spool.tray_uuid and spool.tray_uuid.upper() != tag
    ):
        raise HTTPException(409)
    spool.tray_uuid = tag
    uid = report.get("uid") or None
    if (
        uid
        and not spool.tag_uid
        and not db.scalar(select(m.Spool.id).filter_by(tag_uid=uid))
    ):
        spool.tag_uid = uid


def mirror(db, slot, spool):
    """A Prusa slot shows material and color of its spool for matching."""
    product = db.get(m.Product, spool.product_id) if spool else None
    slot.report = (
        {"material": product.material, "color": (product.colors or [""])[0]}
        if product
        else {}
    )


def load_prusa(db, slot, body, user):
    """Prusa printers report no spool: the user tells Spulenheld what is loaded."""
    if db.scalar(select(m.Spool.id).filter_by(slot_id=slot.id)) or not body.spool_id:
        raise HTTPException(409)
    spool = get(db, m.Spool, body.spool_id)
    if spool.slot_id or spool.status in ("empty", "archived"):
        raise HTTPException(409)
    r.attach(db, spool, slot, user.id)
    mirror(db, slot, spool)
    # A running print takes the spool at once, not only on the next poll.
    r.observe(db, get(db, m.Printer, get(db, m.Ams, slot.ams_id).printer_id))
    db.commit()
    r.changed()
    return {"id": spool.id}


@router.post("/slots/{sid}/unload")
def unload(sid: int, db: DB, user: Editor):
    """Take a spool out by hand; it waits to be put back.

    Prusa slots always need this. AMS slots only for spools assigned by hand:
    a spool identified by its tag leaves when the printer reports it gone.
    """
    with r.lock:
        slot = get(db, m.Slot, sid)
        prusa = get(db, m.Ams, slot.ams_id).kind == "prusa"
        if not prusa and (slot.report or {}).get("uuid"):
            raise HTTPException(409)
        spool = db.scalar(select(m.Spool).filter_by(slot_id=sid))
        if spool is None:
            raise HTTPException(409)
        r.detach(db, spool, user.id, "manual")
        if prusa:
            mirror(db, slot, None)
        db.commit()
        r.changed()
        return {"id": spool.id}


@router.post("/slots/{sid}/assign")
def assign(sid: int, body: Assignment, db: DB, user: Editor):
    with r.lock:
        slot = get(db, m.Slot, sid)
        unit = get(db, m.Ams, slot.ams_id)
        if unit.kind == "prusa":
            return load_prusa(db, slot, body, user)
        p = get(db, m.Printer, unit.printer_id)
        if (
            not slot.report
            or p.status != "online"
            or (slot.report.get("uuid") or None) != body.uuid
        ):
            raise HTTPException(409)
        if db.scalar(select(m.Spool.id).filter_by(slot_id=sid)):
            raise HTTPException(409)
        tag = slot.report.get("uuid")
        if body.spool_id:
            spool = get(db, m.Spool, body.spool_id)
            if spool.slot_id or spool.status in ("empty", "archived"):
                raise HTTPException(409)
            if tag:
                link(db, spool, slot.report)
        elif body.uuid and body.uuid == slot.report.get("uuid"):
            spool = create_rfid(db, slot.report)
        else:
            raise HTTPException(409)
        r.attach(db, spool, slot, user.id)
        r.weigh(db, p, slot, spool)
        db.commit()
        r.changed()
        return {"id": spool.id}


class Return(s.Input):
    location_id: int


@router.post("/spools/{sid}/return")
def put_back(sid: int, body: Return, db: DB, user: Editor):
    with r.lock:
        spool = get(db, m.Spool, sid)
        if not spool.removed:
            raise HTTPException(409)
        spool.location_id = get(db, m.Location, body.location_id).id
        spool.removed = False
        r.log(db, spool, "moved", user.id, "manual")
        db.commit()
        r.changed()
        return {"id": sid}


# The newest snapshot per audience, so clients share one build per version.
_shared: dict[bool, tuple[int, dict]] = {}
_shared_lock = threading.Lock()


def shared_snapshot(admin: bool) -> tuple[int, dict]:
    """The printer snapshot for the current version, built once for all clients.

    It carries the inventory counter, so clients reload inventory, overview
    and history only when more than printer state changed.
    """
    current, inventory = r.counters()
    with _shared_lock:
        hit = _shared.get(admin)
    if hit and hit[0] == current:
        return hit
    with Session(engine) as db:
        state = {**snapshot(db, admin), "stock": inventory}
    with _shared_lock:
        _shared[admin] = (current, state)
    return current, state


def live_role(ws: WebSocket) -> str | None:
    with Session(engine) as db:
        found = credential(ws, db)
        user = db.get(m.User, found.user_id) if found else None
        return user.role if user else None


@router.websocket("/live")
async def live(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).netloc != ws.headers.get("host"):
        await ws.close(code=1008)
        return
    await ws.accept()
    last = -1
    try:
        while True:
            # Database work runs in the threadpool, not in the event loop.
            role = await run_in_threadpool(live_role, ws)
            if role is None:
                await ws.close(code=1008)
                return
            if r.version != last:
                last, state = await run_in_threadpool(shared_snapshot, role == "admin")
                await ws.send_json(state)
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=1)
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        pass
