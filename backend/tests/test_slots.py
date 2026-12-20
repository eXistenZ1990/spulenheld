import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app import models as m
from app import reports
from app.db import Base, database
from app.main import app

admin = {"username": "admin", "password": "testing-only-123"}
TAG = "A1" * 16
OTHER = "B2" * 16


@pytest.fixture
def env(tmp_path, monkeypatch):
    for key in ("PRINTER_WORKERS", "BACKUP_HOURS", "NOTIFY_SECONDS"):
        monkeypatch.setenv(key, "0")
    monkeypatch.setenv("DRYING_SECONDS", "0")
    monkeypatch.setenv("CATALOG_HOURS", "0")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "s" * 40)
    engine = create_engine(f"sqlite:///{tmp_path / 'slots.db'}")

    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    def override():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[database] = override
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        assert c.post("setup", json=admin).status_code == 200
        printer = {
            "name": "X1",
            "host": "printer.local",
            "serial": "S1",
            "model": "X1C",
            "code": "code-123",
        }
        assert c.post("printers", json=printer).status_code == 201
        c.post("brands", json={"name": "Bambu", "tare": 250})
        c.post(
            "products",
            json={
                "name": "Basic",
                "brand_id": 1,
                "material": "PLA",
                "colors": ["#FF0000"],
            },
        )
        spool = {"initial": 1000, "remaining": 700, "tare": 250, "product_id": 1}
        assert c.post("spools", json=spool).status_code == 201
        with Session(engine) as db:
            p = db.scalars(select(m.Printer)).one()
            p.status = "online"
            db.commit()
            trays = [
                {
                    "id": "0",
                    "tray_type": "PLA",
                    "tray_color": "FF0000FF",
                    "tray_uuid": TAG,
                    "remain": 40,
                    "tray_weight": "1000",
                },
                {
                    "id": "1",
                    "tray_type": "PLA",
                    "tray_color": "00FF00FF",
                    "tray_uuid": OTHER,
                    "remain": 40,
                    "tray_weight": "1000",
                },
                {"id": "2", "tray_type": "PETG", "tray_color": "0000FFFF"},
            ]
            reports.apply_report(
                db, p, {"print": {"ams": {"ams": [{"id": "0", "tray": trays}]}}}
            )
        yield c, engine
    app.dependency_overrides.clear()
    engine.dispose()


def spool_of(engine, slot_index):
    with Session(engine) as db:
        slot = db.scalars(select(m.Slot).filter_by(slot_index=slot_index)).one()
        return slot.id, db.scalar(select(m.Spool).filter_by(slot_id=slot.id))


def test_an_rfid_slot_can_take_an_existing_spool(env):
    c, engine = env
    sid, _ = spool_of(engine, 0)
    body = {"spool_id": 1, "uuid": TAG}
    assert c.post(f"slots/{sid}/assign", json=body).status_code == 200
    _, spool = spool_of(engine, 0)
    assert spool.id == 1 and spool.tray_uuid == TAG
    # The tag now belongs to spool 1; another spool cannot take it.
    c.post(
        "spools", json={"initial": 1000, "remaining": 1000, "tare": 0, "product_id": 1}
    )
    other, _ = spool_of(engine, 1)
    assert (
        c.post(f"slots/{other}/assign", json={"spool_id": 1, "uuid": OTHER}).status_code
        == 409
    )


def test_a_spool_created_from_a_tag_starts_at_the_reported_level(env):
    c, engine = env
    sid, _ = spool_of(engine, 1)
    assert c.post(f"slots/{sid}/assign", json={"uuid": OTHER}).status_code == 200
    _, spool = spool_of(engine, 1)
    assert spool.remaining == 400 and spool.initial == 1000


def test_a_manual_ams_assignment_can_be_undone(env):
    c, engine = env
    manual, _ = spool_of(engine, 2)
    tagged, _ = spool_of(engine, 1)
    c.post(
        "products",
        json={"name": "HF", "brand_id": 1, "material": "PETG", "colors": ["#0000FF"]},
    )
    c.post(
        "spools", json={"initial": 1000, "remaining": 900, "tare": 0, "product_id": 2}
    )
    assert c.post(f"slots/{manual}/assign", json={"spool_id": 2}).status_code == 200
    assert c.post(f"slots/{manual}/unload").status_code == 200
    _, spool = spool_of(engine, 2)
    assert spool is None
    with Session(engine) as db:
        assert db.get(m.Spool, 2).removed
    assert c.post(f"slots/{tagged}/assign", json={"uuid": OTHER}).status_code == 200
    # Spools the printer identified by their tag leave when the printer says so.
    assert c.post(f"slots/{tagged}/unload").status_code == 409
