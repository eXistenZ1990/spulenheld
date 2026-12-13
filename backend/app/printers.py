import asyncio
import hashlib
import os
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from . import reports as r
from . import schemas as s
from .auth import DB, Editor, Viewer, credential
from .db import engine
from .transport import discover

router = APIRouter(tags=["Printers"])


class Settings(s.Input):
    name: s.Name
    model: s.Name
    host: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,253}$")
    serial: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    code: str = Field(default="", max_length=128)
    extruders: int = Field(default=1, ge=1, le=8)
    verify: bool = True
    use_remain: bool = False
    reset: bool = False


def admin(user):
    if user.role != "admin":
        raise HTTPException(403)


def get(db, model, id):
    row = db.get(model, id)
    if row is None:
        raise HTTPException(404)
    return row


def snapshot(db):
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
                "name": p.name,
                "host": p.host,
                "serial": p.serial,
                "model": p.model,
                "extruders": p.extruders,
                "status": p.status,
                "verify": p.verify,
                "use_remain": p.use_remain,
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
    return snapshot(db)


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
        p = get(db, m.Printer, pid) if pid else m.Printer(revision=0, firmware="")
        if (
            not pid
            or p.serial != body.serial
            or p.host != body.host
            or body.reset
            or (p.verify and not body.verify)
        ) and not body.code:
            raise HTTPException(422)
        if pid and p.serial != body.serial:
            raise HTTPException(409)
        if body.reset:
            p.certificate = None
        for key, value in body.model_dump(exclude={"code", "reset"}).items():
            setattr(p, key, value)
        if body.code:
            try:
                p.set_code(body.code)
            except ValueError:
                raise HTTPException(503, "SECRET_KEY")
        p.revision += 1
        p.status = "offline"
        db.add(p)
        db.commit()
        r.changed()
        return {"id": p.id}


@router.delete("/printers/{pid}", status_code=204)
def delete(pid: int, db: DB, user: Viewer):
    admin(user)
    with r.lock:
        p = get(db, m.Printer, pid)
        for u in db.scalars(select(m.Ams).filter_by(printer_id=pid)):
            for slot in db.scalars(select(m.Slot).filter_by(ams_id=u.id)):
                spool = db.scalar(select(m.Spool).filter_by(slot_id=slot.id))
                if spool:
                    r.detach(db, spool)
                db.delete(slot)
            db.flush()
            db.delete(u)
        db.flush()
        db.delete(p)
        db.commit()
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
    spool_values = s.Spool(
        product_id=product.id,
        remaining=weight,
        initial=weight,
        tare=brand.tare,
        tray_uuid=report["uuid"],
        tag_uid=report.get("uid") or None,
    )
    spool = m.Spool(**spool_values.model_dump())
    db.add(spool)
    db.flush()
    return spool


@router.post("/slots/{sid}/assign")
def assign(sid: int, body: Assignment, db: DB, user: Editor):
    with r.lock:
        slot = get(db, m.Slot, sid)
        p = get(db, m.Printer, get(db, m.Ams, slot.ams_id).printer_id)
        if (
            not slot.report
            or p.status != "online"
            or (slot.report.get("uuid") or None) != body.uuid
        ):
            raise HTTPException(409)
        if db.scalar(select(m.Spool.id).filter_by(slot_id=sid)):
            raise HTTPException(409)
        if body.spool_id:
            spool = get(db, m.Spool, body.spool_id)
            if (
                spool.slot_id
                or slot.report.get("uuid")
                or spool.status in ("empty", "archived")
            ):
                raise HTTPException(409)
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
            with Session(engine) as db:
                if not credential(ws, db):
                    await ws.close(code=1008)
                    return
                current = r.version
                state = snapshot(db) if current != last else None
            if state is not None:
                await ws.send_json(state)
                last = current
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=1)
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        pass
