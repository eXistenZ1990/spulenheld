from datetime import timedelta

import pytest

from app import models as m
from app import notify
from app.db import database
from app.main import app


@pytest.mark.parametrize(
    "days,hours,due", [(179, 499, False), (180, 0, True), (30, 500, True)]
)
def test_maintenance(client, monkeypatch, days, hours, due):
    now = m.utcnow()
    monkeypatch.setattr(m, "utcnow", lambda: now)
    body = {"connection": "none", "model": "Test", "name": "Workshop"}
    assert client.post("printers", json=body).status_code == 201
    sessions = app.dependency_overrides[database]()
    db = next(sessions)
    try:
        db.add(
            m.Job(
                printer_id=1,
                name="Print",
                file="",
                task="",
                state="failed",
                booking="booked",
                started=now - timedelta(days=days),
                ended=now - timedelta(days=days) + timedelta(hours=hours),
            )
        )
        db.commit()
        status = client.get("overview").json()["maintenance"][0]
        assert (status["days"], status["hours"], status["due"]) == (days, hours, due)
        assert ("maintenance:1" in notify.alerts(db)) == due
        assert client.post("printers/1/maintenance").status_code == 200
        status = client.get("overview").json()["maintenance"][0]
        assert status["serviced"] and not status["due"]
        assert status["hours"] == status["days"] == 0
    finally:
        sessions.close()


def test_meter_and_custom_intervals(client, monkeypatch):
    from datetime import date

    now = m.utcnow()
    monkeypatch.setattr(m, "utcnow", lambda: now)
    body = {"connection": "none", "model": "Test", "name": "Workshop"}
    purchase = (date.today() - timedelta(days=90)).isoformat()
    client.post("printers", json=body)
    client.post("printers", json=dict(body, name="Other"))
    sessions = app.dependency_overrides[database]()
    db = next(sessions)
    try:
        db.add(
            m.Job(
                printer_id=1,
                name="Old",
                file="",
                task="",
                state="finished",
                booking="booked",
                started=now - timedelta(hours=10),
                ended=now,
            )
        )
        db.commit()
        settings = dict(
            body,
            purchased=purchase,
            meter_hours=99.5,
            service_days=90,
            service_hours=100,
        )
        assert client.put("printers/1", json=settings).status_code == 200
        first, other = client.get("overview").json()["maintenance"]
        assert first["days"] == 90 and first["due"] and first["total_hours"] == 99.5
        assert not other["due"] and other["hour_limit"] == 500
        assert client.get("printers").json()["printers"][0]["purchased"] == purchase
        assert (
            client.put("printers/1", json=dict(body, service_days=91)).status_code
            == 200
        )

        def status():
            return client.get("overview").json()["maintenance"][0]

        assert not status()["due"]
        db.add(
            m.Job(
                printer_id=1,
                name="New",
                file="",
                task="",
                state="finished",
                booking="booked",
                started=now,
                ended=now + timedelta(minutes=30),
            )
        )
        db.commit()
        now += timedelta(minutes=30)
        assert status()["due"] and status()["hours"] == 100
        client.post("printers/1/maintenance")
        assert status()["total_hours"] == 100 and status()["hours"] == 0
        assert not status()["due"] and status()["days"] == 0
        for invalid in (
            {"service_days": 0},
            {"service_hours": -1},
            {"meter_hours": -2},
        ):
            assert client.put("printers/1", json={**body, **invalid}).status_code == 422
    finally:
        sessions.close()


def test_service_history(client):
    from datetime import date

    today = date.today()
    body = {
        "connection": "none",
        "model": "Test",
        "name": "Workshop",
        "meter_hours": 800,
        "purchased": (today - timedelta(days=500)).isoformat(),
    }
    for name in ["First", "Second"]:
        assert client.post("printers", json=dict(body, name=name)).status_code == 201
    path = "printers/1/maintenance"

    def add(days, hours):
        return client.post(
            path,
            json={
                "performed": (today - timedelta(days=days)).isoformat(),
                "hours": hours,
                "notes": "  New belt  ",
            },
        )

    def status():
        return client.get("overview").json()["maintenance"][0]

    assert add(10, 701.5).status_code == 200
    assert add(200, 100).status_code == 200
    history = client.get(path).json()
    assert [entry["hours"] for entry in history] == [701.5, 100]
    assert history[0]["notes"] == "New belt"
    assert status()["days"] == 10 and status()["hours"] == 98 and not status()["due"]
    assert client.get("printers/2/maintenance").json() == []
    assert (
        client.delete("printers/2/maintenance/" + str(history[0]["id"])).status_code
        == 404
    )
    for days, hours in [(-1, 500), (501, 20), (20, -1), (5, 801)]:
        assert add(days, hours).status_code == 422
    assert client.delete(path + "/" + str(history[0]["id"])).status_code == 204
    assert status()["due"] and status()["hours"] == 700
    assert client.post(path, json={}).status_code == 200
    assert client.get(path).json()[0]["hours"] == 800
    assert not status()["due"]
    assert client.delete("printers/1").status_code == 204


def test_service_backups(client):
    from tests.test_drying import roundtrip

    client.post(
        "printers", json={"connection": "none", "name": "Test", "model": "Test"}
    )
    path = "printers/1/maintenance"
    client.post(path, json={"notes": "Test note"})
    assert roundtrip(client, lambda obj: None)[1].status_code == 200
    assert client.get(path).json()[0]["notes"] == "Test note"

    def legacy(obj):
        obj["version"] = 3
        del obj["tables"]["printer_services"]
        obj["tables"]["printers"][0]["serviced_at"] = "2024-04-15T12:00:00"

    assert roundtrip(client, legacy)[1].status_code == 200
    history = client.get(path).json()
    assert len(history) == 1 and history[0]["hours"] is None
    assert history[0]["performed"] == "2024-04-15"


def test_edit_service(client):
    from datetime import date

    path = "printers/1/maintenance"
    settings = {
        "connection": "none",
        "name": "Test",
        "model": "Test",
        "meter_hours": 800,
    }
    client.post("printers", json=settings)
    client.post("printers", json=dict(settings, name="Other"))
    earlier = (date.today() - timedelta(days=30)).isoformat()
    client.post(path, json={"performed": earlier, "hours": 600})
    client.post(path, json={"notes": "  New nozzle  "})
    original = client.get(path).json()[0]
    assert original["notes"] == "New nozzle" and original["hours"] == 800
    entry = path + "/" + str(original["id"])
    data = {k: original[k] for k in ("performed", "hours", "notes")}
    data["notes"] = "Cleaned nozzle"
    assert (
        client.put(entry.replace("printers/1", "printers/2"), json=data).status_code
        == 404
    )
    assert client.put(entry, json=data).status_code == 200
    assert client.get(path).json()[0]["notes"] == data["notes"]
    client.put("printers/1", json=dict(settings, meter_hours=850))
    # A note correction preserves the exact confirmation and job-based clock.
    assert client.get("overview").json()["maintenance"][0]["hours"] == 0
    for invalid in (
        {"hours": 851},
        {"hours": None},
        {"performed": (date.today() + timedelta(days=1)).isoformat()},
    ):
        assert client.put(entry, json={**data, **invalid}).status_code == 422
    data.update(
        performed=(date.today() - timedelta(days=40)).isoformat(), hours=550.5, notes=""
    )
    assert client.put(entry, json=data).status_code == 200
    history = client.get(path).json()
    assert len(history) == 2 and history[1] == dict(
        data, id=original["id"], checklist=[]
    )
    assert client.get("overview").json()["maintenance"][0]["hours"] == 250
    data.update(performed=(date.today() - timedelta(days=10)).isoformat(), hours=710)
    assert client.put(entry, json=data).status_code == 200
    status = client.get("overview").json()["maintenance"][0]
    assert status["days"] == 10 and status["hours"] == 140


def test_printer_checklist_snapshots(client):
    from tests.test_drying import roundtrip

    printer = {"connection": "none", "name": "Desk", "model": "Test"}
    tasks = ["Clean rails", "Inspect belt"]
    path = "printers/1/maintenance"
    assert (
        client.post("printers", json=dict(printer, service_checklist=tasks)).status_code
        == 201
    )
    client.post("printers", json=dict(printer, name="Shelf"))
    for invalid in [[" "], ["Belt", " Belt "], ["A\nB"], ["x" * 151]]:
        assert (
            client.put(
                "printers/1", json=dict(printer, service_checklist=invalid)
            ).status_code
            == 422
        )
    client.put("printers/1", json=printer)
    first, second = client.get("printers").json()["printers"]
    assert first["service_checklist"] == tasks and second["service_checklist"] == []
    assert (
        client.post("printers/2/maintenance", json={"completed": tasks}).status_code
        == 409
    )
    assert (
        client.post(path, json={"completed": [tasks[1]], "notes": "Test"}).status_code
        == 200
    )
    client.put("printers/1", json=dict(printer, service_checklist=["Oil screws"]))
    assert roundtrip(client, lambda obj: None)[1].status_code == 200
    assert client.get("printers").json()["printers"][0]["service_checklist"] == [
        "Oil screws"
    ]
    row = client.get(path).json()[0]
    assert row["checklist"] == [
        {"task": tasks[0], "done": False},
        {"task": tasks[1], "done": True},
    ]
    entry = path + "/" + str(row["id"])
    body = {"performed": row["performed"], "hours": row["hours"], "notes": "Updated"}
    assert client.put(entry, json=body).status_code == 200
    assert client.get(path).json()[0]["checklist"] == row["checklist"]
    assert (
        client.put(entry, json=dict(body, completed=["Oil screws"])).status_code == 409
    )
    assert client.put(entry, json=dict(body, completed=tasks)).status_code == 200
    assert all(item["done"] for item in client.get(path).json()[0]["checklist"])
    client.post(path, json={})
    assert client.get(path).json()[0]["checklist"] == [
        {"task": "Oil screws", "done": False}
    ]


def test_a_service_edit_from_an_older_form_is_refused(client):
    path = "printers/1/maintenance"
    client.post(
        "printers",
        json={"connection": "none", "name": "T", "model": "T", "meter_hours": 10},
    )
    client.post(path, json={"notes": "Nozzle"})
    opened = client.get(path).json()[0]
    entry = path + "/" + str(opened["id"])
    expected = {k: opened[k] for k in ("performed", "hours", "notes", "checklist")}
    body = {k: opened[k] for k in ("performed", "hours", "notes")}
    # Someone else corrects the note first.
    first = dict(body, notes="Nozzle and belts", expected=expected)
    assert client.put(entry, json=first).status_code == 200
    stale = client.put(entry, json=dict(body, notes="Only nozzle", expected=expected))
    assert stale.status_code == 409
    assert stale.json()["detail"] == "conflict_changed"
    assert client.get(path).json()[0]["notes"] == "Nozzle and belts"
