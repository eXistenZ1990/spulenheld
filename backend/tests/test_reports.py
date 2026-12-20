import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models as m
from app.db import Base
from app.reports import apply_report, normalize


@pytest.fixture
def setup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        p = m.Printer(
            name="Test",
            serial="ABC",
            host="printer",
            encrypted_code=b"",
            model="X1C",
            extruders=1,
            status="online",
            firmware="",
        )
        db.add(p)
        db.commit()
        yield db, p
    engine.dispose()


@pytest.mark.parametrize(
    ("issue", "model", "count"),
    [(2122, "X1C", 3), (2171, "P1S", 1), (1377, "A1", 1), (2254, "H2D", 2)],
)
def test_hardware(setup, issue, model, count):
    db, p = setup
    p.model = model
    payload = json.loads(
        (Path(__file__).parent / "fixtures" / f"{issue}.json").read_text()
    )
    apply_report(db, p, payload)
    assert db.query(m.Ams).count() == count
    assert db.query(m.Slot).count() >= 4
    if model == "A1":
        assert db.query(m.Ams).one().kind == "AMS lite"
    if model == "H2D":
        assert db.query(m.Ams).filter_by(unit_index=128).one().kind == "AMS HT"


def test_delta_and_external(setup):
    db, p = setup

    def send(tray):
        apply_report(
            db,
            p,
            {
                "print": {
                    "ams": {
                        "ams": [{"id": "0", "info": "13", "tray": [dict(tray, id=2)]}],
                        "tray_now": "2",
                    }
                }
            },
        )

    send({"tray_type": "PLA", "tray_color": "AB1245FF", "tray_uuid": "0" * 32})
    send({"remain": -1})
    slot = db.query(m.Slot).one()
    assert slot.active and slot.report["color"] == "#AB1245" and not slot.report["uuid"]
    assert db.query(m.Ams).one().kind == "AMS 2 Pro"
    apply_report(
        db,
        p,
        {
            "print": {
                "ams": {"ams": [None, "bad", {"id": None}], "tray_now": 254},
                "vt_tray": {"tray_type": "PETG", "id": "254"},
            }
        },
    )
    assert (
        not slot.active
        and db.query(m.Slot).filter_by(active=True).one().report["material"] == "PETG"
    )
    send({})
    assert slot.report == {}


def test_tag_swap():
    assert "remain" not in normalize(
        {"uuid": "AAAA", "remain": 70}, {"tray_uuid": "BBBB"}
    )
    assert normalize({}, {"tray_uuid": "000", "tray_type": ""}) == {}
    assert normalize({}, {"tray_type": "ABS", "tray_color": "bad"})["color"] == ""


def active_slots(db):
    return {
        (u.unit_index, s.slot_index)
        for s, u in db.query(m.Slot, m.Ams).join(m.Ams).filter(m.Slot.active)
    }


def ht_and_ams(**extra):
    tray = {"id": "0", "tray_type": "PLA", "tray_color": "FF0000FF"}
    units = [
        {"id": "0", "tray": [dict(tray, id=str(i)) for i in range(4)]},
        {"id": "128", "tray": [tray]},
    ]
    return {"print": {"ams": {"ams": units, **extra}}}


def test_the_ams_ht_slot_is_active_under_its_unit_id(setup):
    # Bambu Studio decodes tray_now 128-135 as the AMS HT with that id.
    db, p = setup
    apply_report(db, p, ht_and_ams(tray_now="128"))
    assert active_slots(db) == {(128, 0)}
    apply_report(db, p, ht_and_ams(tray_now="3"))
    assert active_slots(db) == {(0, 3)}


def test_dual_extruders_report_the_active_slot_per_extruder(setup):
    # H2D: extruder.state bits 4-7 name the active extruder, its snow holds
    # the slot as (ams id << 8) | slot index.
    db, p = setup
    p.model = "H2D"

    def extruders(current, left, right):
        info = [{"id": 0, "snow": right}, {"id": 1, "snow": left}]
        return {"extruder": {"state": 2 | current << 4, "info": info}}

    payload = ht_and_ams()
    payload["print"]["device"] = extruders(1, 0 << 8 | 2, 128 << 8)
    apply_report(db, p, payload)
    assert active_slots(db) == {(0, 2)}
    apply_report(db, p, {"print": {"device": extruders(0, 0 << 8 | 2, 128 << 8)}})
    assert active_slots(db) == {(128, 0)}
    # An unloaded extruder (slot 0xFF) or one that is switching (id 0xF) clears
    # nothing it cannot decode.
    apply_report(db, p, {"print": {"device": extruders(15, 0xFFFF, 0xFFFF)}})
    assert active_slots(db) == {(128, 0)}
    apply_report(db, p, {"print": {"device": extruders(0, 0xFFFF, 0xFF << 8 | 0xFF)}})
    assert active_slots(db) == set()


def test_an_extruder_delta_without_slots_keeps_the_active_slot(setup):
    db, p = setup
    payload = ht_and_ams(tray_now="128")
    apply_report(db, p, payload)
    apply_report(
        db,
        p,
        {"print": {"ams": {"tray_now": "1"}, "device": {"extruder": {"state": 18}}}},
    )
    assert active_slots(db) == {(128, 0)}
