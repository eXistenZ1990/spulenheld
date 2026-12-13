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
