import datetime as dt
import json

import pytest
from test_api import admin, client  # noqa: F401 - shared fixture

from app import drying
from app import models as m
from app.db import database
from app.main import app

TODAY = dt.date.today()
HOUR = dt.timedelta(hours=1)


def session():
    return next(app.dependency_overrides[database]())


def product(client, material="PLA"):  # noqa: F811
    if not client.get("brands").json():
        client.post("brands", json={"name": "Brand", "tare": 200})
    body = {"name": material, "brand_id": 1, "colors": ["#123456"]}
    return client.post("products", json=body | {"material": material}).json()["id"]


def spool(client, pid, **extra):  # noqa: F811
    body = {"product_id": pid, "initial": 1000, "remaining": 800, "tare": 200}
    return client.post("spools", json=body | extra).json()


def exposed(sid, hours=None):
    db = session()
    row = db.get(m.Spool, sid)
    if hours is not None:
        # Counted from the last sample on, as if set before it.
        row.exposed_hours = hours
        row.exposed_from = None
        db.commit()
    return row.exposed_hours


@pytest.mark.parametrize(
    ("material", "days"),
    [
        ("PLA", 60),
        ("pla+", 60),
        ("PETG-CF", 30),
        ("PCTG", 30),
        ("PC-ABS", 5),
        ("PA6-GF", 5),
        ("PPA-CF", 5),
        ("Nylon", 5),
        ("BVOH", 3),
        ("PVB", 14),
        ("TPE", 10),
        ("PEBA 90A", 10),
        ("HIPS", 21),
        ("", 21),
    ],
)
def test_deadline_uses_the_longest_matching_material(material, days):
    assert drying.deadline(material, drying.DEFAULTS, 21) == days


def test_sample_counts_only_spools_in_humid_air(client):  # noqa: F811
    pid = product(client)
    humid = client.post("locations", json={"name": "Shelf"}).json()["id"]
    box = client.post("locations", json={"name": "Box", "dry": True}).json()
    assert box["dry"] is True
    opened = TODAY.isoformat()
    on_shelf = spool(client, pid, location_id=humid, opened=opened)["id"]
    in_box = spool(client, pid, location_id=box["id"], opened=opened)["id"]
    sealed = spool(client, pid, location_id=humid)["id"]
    archived = spool(client, pid, opened=opened, status="archived")["id"]
    # Created before the session below starts writing: SQLite locks the file.
    in_ams = [spool(client, pid, opened=opened)["id"] for _ in range(3)]
    db = session()
    printer = m.Printer(
        name="X1",
        serial="S1",
        host="x1.local",
        model="X1C",
        extruders=1,
        status="online",
        firmware="",
    )
    printer.set_code("unused-code")
    db.add(printer)
    db.flush()
    loaded = {}
    for index, level in enumerate((2.0, 4.0, None)):
        unit = m.Ams(
            printer_id=printer.id, kind="AMS", unit_index=index, humidity=level
        )
        db.add(unit)
        db.flush()
        slot = m.Slot(ams_id=unit.id, slot_index=0)
        db.add(slot)
        db.flush()
        loaded[level] = in_ams[index]
        db.get(m.Spool, loaded[level]).slot_id = slot.id
    db.commit()
    for sid in [on_shelf, in_box, archived, *loaded.values()]:
        exposed(sid, 0.0)
    start = dt.datetime(2026, 1, 1, 12)
    drying.sample(db, start)
    drying.sample(db, start + 2 * HOUR)
    drying.sample(db, start + 3 * HOUR)
    hours = {sid: exposed(sid) for sid in (on_shelf, in_box, sealed, archived)}
    assert hours == {on_shelf: 3.0, in_box: 0.0, sealed: 0.0, archived: 0.0}
    # Below the humidity limit (default 4) an AMS is dry; unknown is humid.
    assert [exposed(loaded[level]) for level in (2.0, 4.0, None)] == [0.0, 3.0, 3.0]


def test_a_clock_moving_backwards_counts_nothing(client):  # noqa: F811
    sid = spool(client, product(client), opened=TODAY.isoformat())["id"]
    exposed(sid, 0.0)
    db = session()
    start = dt.datetime(2026, 1, 1, 12)
    drying.sample(db, start)
    drying.sample(db, start - 5 * HOUR)
    assert exposed(sid) == 0.0
    drying.sample(db, start - 4 * HOUR)
    assert exposed(sid) == 1.0


def test_drying_resets_the_time_in_air(client):  # noqa: F811
    sid = spool(client, product(client), opened="2026-01-01")["id"]
    exposed(sid, 500.0)
    entry = {"date": "2026-02-01", "hours": 4, "temp": 50, "dryer": " Box A "}
    created = client.post(f"spools/{sid}/dryings", json=entry)
    assert created.status_code == 201
    assert created.json()["dryer"] == "Box A"
    row = client.get(f"spools/{sid}").json()
    assert row["dried"] == "2026-02-01"
    # Back-dated: the hours since that date exceed the 500 counted, so the
    # drying cannot add time in air (see the back-dated drying test).
    assert row["exposed_days"] == round(500 / 24, 1)
    assert row["dry_limit_days"] == 30  # no deadlines stored: the general one
    # An older drying joins the history but changes neither date nor time.
    exposed(sid, 48.0)
    assert client.post(f"spools/{sid}/dryings", json={"date": "2026-01-15"}).is_success
    row = client.get(f"spools/{sid}").json()
    assert (row["dried"], row["exposed_days"]) == ("2026-02-01", 2.0)
    history = client.get(f"spools/{sid}/dryings").json()
    assert [h["date"] for h in history] == ["2026-02-01", "2026-01-15"]
    assert client.get("dryers").json() == ["Box A"]
    events = client.get(f"spools/{sid}/events").json()
    assert [e["kind"] for e in events][:2] == ["dried", "dried"]
    assert events[1]["data"]["temp"] == 50
    # Deleting the newest drying falls back to the older date.
    newest_id = history[0]["id"]
    # The path names the spool, so a page showing another spool deletes nothing.
    other = spool(client, 1)["id"]
    assert client.delete(f"spools/{other}/dryings/{newest_id}").status_code == 404
    assert client.delete(f"spools/{sid}/dryings/{newest_id}").status_code == 204
    assert client.get(f"spools/{sid}").json()["dried"] == "2026-01-15"
    assert client.delete(f"spools/{sid}/dryings/{newest_id}").status_code == 404
    # Ids are never reused, so that stale id cannot hit a new drying.
    assert client.post(f"spools/{sid}/dryings", json={}).json()["id"] > newest_id


def test_drying_defaults_to_today_and_validates(client):  # noqa: F811
    sid = spool(client, product(client))["id"]
    assert client.post(f"spools/{sid}/dryings", json={}).json()["date"] == str(TODAY)
    tomorrow = (TODAY + dt.timedelta(days=1)).isoformat()
    later = (TODAY + dt.timedelta(days=2)).isoformat()
    # A browser east of the server may already be a day ahead.
    assert client.post(f"spools/{sid}/dryings", json={"date": tomorrow}).is_success
    for bad in (
        {"date": later},
        {"hours": 0},
        {"hours": 73},
        {"temp": 29},
        {"temp": 121},
        {"dryer": "x" * 65},
        {"extra": 1},
    ):
        assert client.post(f"spools/{sid}/dryings", json=bad).status_code == 422, bad
    assert client.post("spools/999/dryings", json={}).status_code == 404
    assert client.get("spools/999/dryings").status_code == 404


def test_readers_may_look_but_not_dry(client):  # noqa: F811
    sid = spool(client, product(client))["id"]
    reader = dict(admin, username="reader")
    client.post("users", json=dict(reader, role="reader"))
    client.post("login", json=reader)
    assert client.get(f"spools/{sid}/dryings").status_code == 200
    assert client.get("drying-limits").status_code == 200
    assert client.post(f"spools/{sid}/dryings", json={}).status_code == 403
    assert client.put("drying-limits", json={"items": []}).status_code == 403


def test_the_spool_form_records_a_newer_dried_date(client):  # noqa: F811
    row = spool(client, product(client), opened="2026-01-01")
    body = {k: row[k] for k in ("product_id", "initial", "remaining", "tare")}
    body["opened"] = "2026-01-01"
    client.put(f"spools/{row['id']}", json=body | {"dried": "2026-03-01"})
    client.put(f"spools/{row['id']}", json=body | {"dried": "2026-02-01"})
    client.put(f"spools/{row['id']}", json=body | {"dried": None})
    history = client.get(f"spools/{row['id']}/dryings").json()
    assert [(h["date"], h["hours"]) for h in history] == [("2026-03-01", None)]
    # A stale form cannot move the date behind the newest drying.
    assert client.get(f"spools/{row['id']}").json()["dried"] == "2026-03-01"
    kinds = [e["kind"] for e in client.get(f"spools/{row['id']}/events").json()]
    # Only the accepted date is an event; the refused corrections are not.
    assert kinds.count("dried") == 1


def test_opening_starts_with_the_days_since_opening(client):  # noqa: F811
    ten_days = (TODAY - dt.timedelta(days=10)).isoformat()
    assert spool(client, product(client), opened=ten_days)["exposed_days"] >= 10
    sealed = spool(client, 1)
    assert sealed["exposed_days"] == 0
    body = {k: sealed[k] for k in ("product_id", "initial", "remaining", "tare")}
    opened = client.put(f"spools/{sealed['id']}", json=body | {"opened": ten_days})
    assert opened.json()["exposed_days"] >= 10


def test_warning_follows_the_material_deadline(client):  # noqa: F811
    limits = {
        "items": [{"material": "pla", "days": 60}, {"material": "TPU", "days": 10}]
    }
    stored = client.put("drying-limits", json=limits).json()
    assert stored == [{"material": "PLA", "days": 60}, {"material": "TPU", "days": 10}]
    pla, tpu, hips = (product(client, x) for x in ("PLA", "TPU 95A", "HIPS"))
    opened = TODAY.isoformat()
    spools = {x: spool(client, x, opened=opened)["id"] for x in (pla, tpu, hips)}
    for sid in spools.values():
        exposed(sid, 15 * 24 + 1)
    assert client.get("overview").json()["dry"] == [spools[tpu]]
    assert client.get(f"spools/{spools[tpu]}").json()["dry_limit_days"] == 10
    # Unknown materials use the general deadline (30 days by default).
    exposed(spools[hips], 31 * 24)
    assert set(client.get("overview").json()["dry"]) == {spools[tpu], spools[hips]}
    # Zero days switch the warning off for that material.
    limits["items"][1]["days"] = 0
    client.put("drying-limits", json=limits)
    assert client.get("overview").json()["dry"] == [spools[hips]]
    assert client.get(f"spools/{spools[tpu]}").json()["dry_limit_days"] is None


def test_drying_limits_are_validated(client):  # noqa: F811
    twice = {
        "items": [{"material": "PLA", "days": 1}, {"material": " pla ", "days": 2}]
    }
    assert client.put("drying-limits", json=twice).status_code == 422
    for bad in ({"material": "", "days": 1}, {"material": "PLA", "days": -1}):
        assert client.put("drying-limits", json={"items": [bad]}).status_code == 422
    many = [{"material": f"M{i}", "days": 1} for i in range(101)]
    assert client.put("drying-limits", json={"items": many}).status_code == 422


def test_deleting_a_spool_removes_its_dryings(client):  # noqa: F811
    sid = spool(client, product(client))["id"]
    client.post(f"spools/{sid}/dryings", json={})
    assert client.delete(f"spools/{sid}").status_code == 204
    assert session().query(m.Drying).count() == 0


def test_backfill_matches_the_old_rule(client):  # noqa: F811
    sid = spool(client, product(client), opened="2026-01-01", dried="2026-01-10")["id"]
    db = session()
    db.query(m.Drying).delete()
    db.commit()
    drying.backfill(db, dt.datetime(2026, 1, 20))
    db.commit()
    assert exposed(sid) == 10 * 24
    assert [(d.spool_id, d.date) for d in db.query(m.Drying)] == [
        (sid, dt.date(2026, 1, 10))
    ]
    assert {r.material for r in db.query(m.DryingLimit)} == set(drying.DEFAULTS)


def roundtrip(client, change):  # noqa: F811
    """Back up, let `change` edit the decoded backup, then restore it."""
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    change(obj)
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    headers = {"Content-Type": "application/octet-stream"}
    data = backups.cipher().encrypt(buf.getvalue())
    response = client.post("restore", content=data, headers=headers)
    client.post("login", json=admin)
    return obj, response


def test_backups_keep_dryings_but_not_the_clock(client):  # noqa: F811
    sid = spool(client, product(client), opened="2026-01-01")["id"]
    client.post(f"spools/{sid}/dryings", json={"date": "2026-01-05", "hours": 3})
    client.put("drying-limits", json={"items": [{"material": "PLA", "days": 7}]})
    drying.sample(session())
    exposed(sid, 30.0)
    obj, response = roundtrip(client, lambda obj: None)
    assert response.status_code == 200
    assert obj["version"] == 6 and "drying_clock" not in obj["tables"]
    assert client.get(f"spools/{sid}/dryings").json()[0]["hours"] == 3
    assert client.get("drying-limits").json() == [{"material": "PLA", "days": 7}]
    assert client.get(f"spools/{sid}").json()["exposed_days"] == 1.2
    assert session().get(m.DryingClock, 1) is None


def test_restoring_an_older_backup_fills_in_drying_data(client):  # noqa: F811
    sid = spool(client, product(client), opened="2026-01-01", dried="2026-01-10")["id"]
    location = client.post("locations", json={"name": "Rack", "dry": True}).json()

    def older(obj):
        obj["version"] = 2
        for table in ("dryings", "drying_limits"):
            obj["tables"].pop(table)
        for row in obj["tables"]["spools"]:
            del row["exposed_hours"]
        for row in obj["tables"]["locations"]:
            del row["dry"]

    assert roundtrip(client, older)[1].status_code == 200
    history = client.get(f"spools/{sid}/dryings").json()
    assert [(h["date"], h["hours"]) for h in history] == [("2026-01-10", None)]
    assert (
        client.get(f"spools/{sid}").json()["exposed_days"]
        >= (TODAY - dt.date(2026, 1, 10)).days
    )
    assert client.get(f"locations/{location['id']}").json()["dry"] is False
    limits = {r["material"] for r in client.get("drying-limits").json()}
    assert limits == set(drying.DEFAULTS)


def test_current_backups_must_list_the_drying_tables(client):  # noqa: F811
    _, response = roundtrip(client, lambda obj: obj["tables"].pop("dryings"))
    assert response.status_code == 422


def test_imported_spools_start_with_their_dates(client):  # noqa: F811
    opened = (TODAY - dt.timedelta(days=20)).isoformat()
    dried = (TODAY - dt.timedelta(days=5)).isoformat()
    spool(client, product(client), opened=opened, dried=dried)
    raw = client.get("export/json").content
    db = session()
    db.query(m.Drying).delete()
    db.commit()
    imported = client.post(
        "import/json?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=raw,
    )
    assert imported.status_code == 200
    copy = max(client.get("spools").json(), key=lambda r: r["id"])
    assert 5 <= copy["exposed_days"] < 6
    history = client.get(f"spools/{copy['id']}/dryings").json()
    assert [h["date"] for h in history] == [dried]


def test_spool_writes_refuse_future_dried_dates(client):  # noqa: F811
    pid = product(client)
    later = (TODAY + dt.timedelta(days=2)).isoformat()
    body = {"product_id": pid, "initial": 1000, "remaining": 800, "tare": 200}
    assert client.post("spools", json=body | {"dried": later}).status_code == 422
    sync = {"operation": "0" * 8 + "-0000-0000-0000-" + "0" * 12, "spool": body}
    sync["spool"] = body | {"dried": later}
    assert client.post("mobile/sync", json=sync).status_code == 422
    row = spool(client, pid)
    # One day of slack for browsers east of the server.
    tomorrow = (TODAY + dt.timedelta(days=1)).isoformat()
    put = client.put(f"spools/{row['id']}", json=body | {"dried": tomorrow})
    assert put.status_code == 200
    exported = client.get("export/json").json()
    for item in exported["spools"]:
        item["dried"] = later
    headers = {"Content-Type": "application/octet-stream"}
    imported = client.post(
        "import/json?preview=false", headers=headers, content=json.dumps(exported)
    )
    assert imported.status_code == 422


def test_a_reset_does_not_regain_downtime(client):  # noqa: F811
    sid = spool(client, product(client), opened=TODAY.isoformat())["id"]
    db = session()
    start = dt.datetime(2026, 1, 1, 12)
    drying.sample(db, start)  # last sample before ten days of downtime
    back = start + dt.timedelta(days=10)
    drying.restart(db.get(m.Spool, sid), 0.0, back)  # dried right after restart
    other = spool(client, 1, opened=TODAY.isoformat())["id"]
    db.get(m.Spool, other).exposed_from = None
    db.get(m.Spool, other).exposed_hours = 0.0
    db.commit()
    drying.sample(db, back + HOUR)
    assert exposed(sid) == 1.0
    # A spool not reset meanwhile gains the whole gap, as before.
    assert exposed(other) == 10 * 24 + 1.0


def test_the_loop_samples_at_once(client, monkeypatch):  # noqa: F811
    import threading

    monkeypatch.setattr(drying, "engine", session().get_bind())
    stop = threading.Event()
    stop.set()
    drying.loop(stop)
    assert session().get(m.DryingClock, 1) is not None


def test_a_stale_edit_counts_from_the_newest_drying(client):  # noqa: F811
    row = spool(client, product(client))
    client.post(f"spools/{row['id']}/dryings", json={})
    body = {k: row[k] for k in ("product_id", "initial", "remaining", "tare")}
    opened = (TODAY - dt.timedelta(days=20)).isoformat()
    edited = client.put(f"spools/{row['id']}", json=body | {"opened": opened})
    assert edited.json()["dried"] == str(TODAY)
    assert edited.json()["exposed_days"] < 1


def test_a_corrected_opening_date_can_only_shorten_the_time(client):  # noqa: F811
    early = (TODAY - dt.timedelta(days=60)).isoformat()
    row = spool(client, product(client), opened=early)
    assert row["exposed_days"] >= 60
    body = {k: row[k] for k in ("product_id", "initial", "remaining", "tare")}
    later = client.put(f"spools/{row['id']}", json=body | {"opened": str(TODAY)})
    assert later.json()["exposed_days"] < 1
    earlier = (TODAY - dt.timedelta(days=30)).isoformat()
    again = client.put(f"spools/{row['id']}", json=body | {"opened": earlier})
    assert again.json()["exposed_days"] < 1


@pytest.mark.parametrize("level", [0.0, -1.0, 6.0])
def test_invalid_ams_humidity_counts_as_humid(client, level):  # noqa: F811
    sid = spool(client, product(client), opened=TODAY.isoformat())["id"]
    db = session()
    printer = m.Printer(
        name="X1",
        serial="S1",
        host="x1.local",
        model="X1C",
        extruders=1,
        status="online",
        firmware="",
    )
    printer.set_code("unused-code")
    db.add(printer)
    db.flush()
    unit = m.Ams(printer_id=printer.id, kind="AMS", unit_index=0, humidity=level)
    db.add(unit)
    db.flush()
    slot = m.Slot(ams_id=unit.id, slot_index=0)
    db.add(slot)
    db.flush()
    db.get(m.Spool, sid).slot_id = slot.id
    db.commit()
    assert [x for x, _ in drying.humid(db)] == [sid]


def test_due_spools_carry_their_current_time_in_air(client):  # noqa: F811
    client.put("drying-limits", json={"items": [{"material": "PLA", "days": 30}]})
    sid = spool(client, product(client), opened=TODAY.isoformat())["id"]
    exposed(sid, 30 * 24 + 1)  # 30.04 days: rounds to 30.0 but is due
    row = client.get(f"spools/{sid}").json()
    assert (row["exposed_days"], row["dry_due"]) == (30.0, True)
    overview = client.get("overview").json()
    assert overview["dry"] == [sid]
    assert overview["exposure"] == [
        {"id": sid, "exposed_days": 30.0, "dry_limit_days": 30, "dry_due": True}
    ]


def test_a_back_dated_drying_counts_the_time_since_its_date(client):  # noqa: F811
    pid = product(client)
    two_days = (TODAY - dt.timedelta(days=2)).isoformat()
    row = spool(client, pid, opened="2026-01-01", price=25.0)
    exposed(row["id"], 500.0)
    assert client.post(
        f"spools/{row['id']}/dryings", json={"date": two_days}
    ).is_success
    # Like the same date entered in the spool form: the hours since that date.
    via_api = client.get(f"spools/{row['id']}").json()["exposed_days"]
    assert 2 <= via_api < 3
    form = spool(client, pid, opened="2026-01-01")
    exposed(form["id"], 500.0)
    body = {k: form[k] for k in ("product_id", "initial", "remaining", "tare")}
    edited = client.put(
        f"spools/{form['id']}", json=body | {"opened": "2026-01-01", "dried": two_days}
    )
    assert edited.json()["exposed_days"] == via_api
    # A drying today has just finished.
    assert client.post(f"spools/{row['id']}/dryings", json={}).is_success
    assert client.get(f"spools/{row['id']}").json()["exposed_days"] == 0
    # A back-dated drying never adds time beyond what was counted.
    exposed(row["id"], 5.0)
    week = (TODAY - dt.timedelta(days=7)).isoformat()
    other = spool(client, pid, opened="2026-01-01")["id"]
    exposed(other, 5.0)
    assert client.post(f"spools/{other}/dryings", json={"date": week}).is_success
    assert exposed(other) == 5.0
    # The event locks the price per gram like other events do.
    events = client.get(f"spools/{row['id']}/events").json()
    dried = [e for e in events if e["kind"] == "dried"]
    assert dried and all(e["data"]["price"] == 0.025 for e in dried)


def test_an_invalid_drying_interval_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("DRYING_SECONDS", "1m")
    assert drying.interval() == 60
    monkeypatch.setenv("DRYING_SECONDS", "-5")
    assert drying.interval() == 0
