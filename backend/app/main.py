import hashlib
import json
import os
import threading
from contextlib import asynccontextmanager
from math import pi
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import (
    auth,
    backups,
    bambu,
    barcodes,
    catalog,
    catalogsync,
    cloudaccounts,
    consumption,
    costs,
    drying,
    external,
    homeassistant,
    notify,
    offers,
    overview,
    printercatalog,
    printers,
    printersync,
    reports,
    transfer,
)
from . import models as m
from . import schemas as s
from .auth import DB, Editor, Viewer, router
from .pricing import price_lock
from .transport import lifespan


@asynccontextmanager
async def startup(app):
    stop = threading.Event()
    async with lifespan(app):
        if os.getenv("BAMBU_SHOP") == "1":
            threading.Thread(target=bambu.loop, args=(stop,), daemon=True).start()
        if backups.interval():
            threading.Thread(
                target=backups.scheduled, args=(stop,), daemon=True
            ).start()
        if os.getenv("NOTIFY_SECONDS", "60") != "0":
            threading.Thread(target=notify.loop, args=(stop,), daemon=True).start()
        if drying.interval():
            threading.Thread(target=drying.loop, args=(stop,), daemon=True).start()
        if catalogsync.interval() > 0 and catalogsync.urls():
            threading.Thread(target=catalogsync.loop, args=(stop,), daemon=True).start()
        if catalogsync.interval() > 0 and printersync.repo():
            threading.Thread(target=printersync.loop, args=(stop,), daemon=True).start()
        if os.getenv("HA_MQTT_HOST"):
            publisher = homeassistant.Publisher()
            threading.Thread(target=publisher.run, args=(stop,), daemon=True).start()
        try:
            yield
        finally:
            stop.set()
            notify.wake()


app = FastAPI(lifespan=startup, title="Spulenheld", version="1.0")


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    # SQLite and PostgreSQL name the broken constraint differently.
    text = str(exc.orig).lower()
    used = "foreign key" in text or getattr(exc.orig, "sqlstate", "") == "23503"
    return JSONResponse(
        {"detail": "conflict_in_use" if used else "conflict_duplicate"}, 409
    )


def invalid_field(error) -> str | int:
    """The field an error is about; checks across fields name it as message."""
    if error["loc"] == ("body",) and error["type"] == "value_error":
        return str(error["ctx"]["error"])
    return error["loc"][-1]


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"fields": [invalid_field(e) for e in exc.errors()]}, 422)


@app.middleware("http")
async def headers(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "cross-site"}, 403)
    response = await call_next(request)
    renewed = getattr(request.state, "renewed", None)
    if renewed:
        auth.session_cookie(response, renewed)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api") and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


def record(db, spool, user, kind, operation=None):
    db.add(
        m.Event(
            spool_id=spool.id,
            user_id=user.id,
            kind=kind,
            source="mobile" if operation else "manual",
            operation=operation,
            data={
                **({"operation": operation} if operation else {}),
                "location_id": spool.location_id,
                "remaining": spool.remaining,
                "slot_id": spool.slot_id,
                "status": spool.status,
                **price_lock(db, spool),
            },
        )
    )


def present(row, db):
    if not isinstance(row, m.Spool):
        return row
    p = db.get(m.Product, row.product_id)
    length = row.remaining / (pi * (p.diameter / 2) ** 2 * p.density)
    return {
        **s.Spool.model_validate(row, from_attributes=True).model_dump(),
        "id": row.id,
        "slot_id": row.slot_id,
        "meters": round(length, 2),
        "percent": round(100 * row.remaining / row.initial, 1),
        "number": f"S-{row.id:04}",
        **drying.view(db, row),
    }


def register(model, schema, output):
    path = "/" + model.__tablename__

    def find(db, item_id):
        row = db.get(model, item_id)
        if row is None:
            raise HTTPException(404)
        return row

    def save(db, row, body, user, operation=None):
        new = row.id is None
        if isinstance(row, m.Location):
            parent = body.parent_id
            seen = {row.id}
            while parent is not None:
                if parent in seen:
                    raise HTTPException(409, "conflict_cycle")
                seen.add(parent)
                parent = find(db, parent).parent_id
        values = body.model_dump(exclude={"loaded_remaining"})
        if isinstance(row, m.Product):
            if not new and "barcodes" not in body.model_fields_set:
                # Codes learned by the app meanwhile survive edits that leave them out.
                values = {k: v for k, v in values.items() if k != "barcodes"}
            barcodes.ensure_unique(db, row.id, values.get("barcodes", []))
        if isinstance(row, m.Spool) and not new:
            # Tags a printer or the app learned meanwhile survive edits that leave
            # them out, such as a form opened before the spool was loaded.
            for key in ("tray_uuid", "tag_uid", "nfc_id"):
                if key not in body.model_fields_set:
                    values.pop(key, None)
                    setattr(body, key, getattr(row, key))
            # Clients that do not know the empty spool's name keep it as long as
            # they keep its weight.
            if "empty_spool" not in body.model_fields_set and body.tare == row.tare:
                values.pop("empty_spool")
        changes = []
        # Drying rules compare the dates before and after this save.
        before = (
            {"opened": row.opened, "dried": row.dried}
            if isinstance(row, m.Spool) and not new
            else {}
        )
        loaded = getattr(body, "loaded_remaining", None)
        if isinstance(row, m.Spool) and not new and loaded == body.remaining:
            values["remaining"] = body.remaining = row.remaining
        if isinstance(row, m.Spool) and not new:
            if row.slot_id and (
                body.location_id
                or body.tray_uuid != row.tray_uuid
                or body.product_id != row.product_id
            ):
                raise HTTPException(409, "conflict_slot")
            if body.location_id:
                row.removed = False
            if row.location_id != body.location_id:
                changes.append("moved")
            if row.remaining != body.remaining:
                changes.append("weighed")
        for key, value in values.items():
            setattr(row, key, value)
        db.add(row)
        db.flush()
        if isinstance(row, m.Spool):
            drying.edited(db, row, before, user.id)
            # Only a "dried" date that survived the drying rules is an event.
            if not new and row.dried != before["dried"]:
                changes.append("dried")
            for kind in changes or ["created" if new else "updated"]:
                record(db, row, user, kind, operation)
        db.commit()
        reports.changed()
        return present(row, db)

    if model is m.Spool:

        @router.post("/mobile/sync", response_model=s.Receipt)
        def sync(body: s.MobileEdit, db: DB, user: Editor):
            with reports.lock:
                previous = db.scalar(
                    select(m.Event.spool_id).where(
                        m.Event.user_id == user.id,
                        m.Event.source == "mobile",
                        m.Event.operation == body.operation,
                    )
                )
                if previous:
                    return {"id": previous}
                row = find(db, body.spool_id) if body.spool_id else m.Spool()
                save(db, row, body.spool, user, body.operation)
                return {"id": row.id}

    @router.get(path, response_model=list[output], tags=[path])  # type: ignore[valid-type]
    def listing(db: DB, user: Viewer):
        # The session forgets products nobody holds and would then load one per
        # spool; keeping them here answers every lookup from memory.
        _products = list(db.scalars(select(m.Product))) if model is m.Spool else []
        return [
            present(row, db)
            for row in db.scalars(select(model).order_by(model.id.desc()))
        ]

    @router.get(path + "/{item_id}", response_model=output, tags=[path])
    def detail(item_id: int, db: DB, user: Viewer):
        return present(find(db, item_id), db)

    @router.post(path, status_code=201, response_model=output, tags=[path])
    def create(body: schema, db: DB, user: Editor):  # type: ignore[valid-type]
        # The lock keeps barcode uniqueness checks of parallel writes consistent.
        with reports.lock:
            return save(db, model(), body, user)

    @router.put(path + "/{item_id}", response_model=output, tags=[path])
    def update(item_id: int, body: schema, db: DB, user: Editor):  # type: ignore[valid-type]
        with reports.lock:
            return save(db, find(db, item_id), body, user)

    @router.delete(path + "/{item_id}", status_code=204, tags=[path])
    def delete(item_id: int, db: DB, user: Editor):
        with reports.lock:
            row = find(db, item_id)
            if isinstance(row, m.Spool):
                if row.slot_id:
                    raise HTTPException(409, "conflict_slot")
                record(db, row, user, "deleted")
            db.delete(row)
            db.commit()
            reports.changed()


register(m.Brand, s.Brand, s.BrandOut)
register(m.EmptySpool, s.EmptySpool, s.EmptySpoolOut)
register(m.Location, s.Location, s.LocationOut)
register(m.Product, s.Product, s.ProductOut)
register(m.Spool, s.SpoolEdit, s.SpoolOut)


@router.get("/spools/{item_id}/events")
def events(item_id: int, user: Viewer, db: DB):
    return list(
        db.scalars(
            select(m.Event).filter_by(spool_id=item_id).order_by(m.Event.id.desc())
        )
    )


for module in (overview, transfer, backups, drying, offers):
    app.include_router(module.router, prefix="/api/v1")
app.include_router(printers.router, prefix="/api/v1")
app.include_router(cloudaccounts.router, prefix="/api/v1")
app.include_router(consumption.router, prefix="/api/v1")
app.include_router(costs.router, prefix="/api/v1")
app.include_router(notify.router, prefix="/api/v1")
app.include_router(catalog.router, prefix="/api/v1")
app.include_router(barcodes.router, prefix="/api/v1")
app.include_router(printercatalog.router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")
# Before the SPA fallback below, which would answer every unknown path.
external.install(app)
static = Path("static")
if static.is_dir():
    app.mount("/assets", StaticFiles(directory=static / "assets"))

    @app.get("/sw.js", include_in_schema=False)
    def worker():
        assets = ["/", "/manifest.webmanifest", "/icon-192.png", "/icon-512.png"] + [
            "/assets/" + p.name for p in (static / "assets").iterdir()
        ]
        code = (
            (static / "sw.js")
            .read_text(encoding="utf-8")
            .replace("__ASSETS__", json.dumps(assets))
        )
        return Response(
            code.replace("__BUILD__", hashlib.sha256(code.encode()).hexdigest()[:16]),
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/{path:path}", include_in_schema=False)
    def index(path: str):
        if path in ("manifest.webmanifest", "icon-192.png", "icon-512.png"):
            return FileResponse(static / path)
        if path.startswith(("api/", "d/")):
            raise HTTPException(404)
        return FileResponse(static / "index.html")
