from datetime import date, timedelta

from sqlalchemy import select
from test_api import client  # noqa: F401 - shared fixture

from app import costs
from app import models as m
from app.db import database
from app.main import app

SPOOL = {"product_id": 1, "initial": 1000, "tare": 200, "remaining": 1000}


def session():
    return next(app.dependency_overrides[database]())


def stock(client, price=20, **spool):  # noqa: F811
    client.post("brands", json={"name": "B"})
    client.post(
        "products",
        json={
            "name": "Basic",
            "brand_id": 1,
            "material": "PLA",
            "colors": ["#112233"],
            "color_name": "Blau",
            "price": price,
        },
    )
    return client.post("spools", json={**SPOOL, **spool}).json()


def weigh(client, spool, grams, **extra):  # noqa: F811
    body = {**SPOOL, **{k: spool[k] for k in SPOOL}, **extra, "remaining": grams}
    response = client.put(f"spools/{spool['id']}", json=body)
    assert response.status_code == 200
    return response.json()


def shift(spool_id, days):
    """Move all events of a spool into the past."""
    db = session()
    for e in db.scalars(select(m.Event).filter_by(spool_id=spool_id)):
        e.created -= timedelta(days=days)
    db.commit()


def report(client, **params):  # noqa: F811
    response = client.get("costs", params={"tz": "UTC", **params})
    assert response.status_code == 200
    return response.json()


def test_consumption_is_priced_per_day(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 800)
    data = report(client, days=7)
    today = data["days"][-1]
    assert len(data["days"]) == 7
    assert today["grams"] == 200
    assert today["cost"] == 4.0
    assert today["value"] == 16.0
    assert data["totals"]["cost"] == 4.0
    assert data["totals"]["per_day"] == round(4 / 7, 2)


def test_event_price_is_locked(client):  # noqa: F811
    spool = stock(client)
    spool = weigh(client, spool, 800)
    weigh(client, spool, 800, price=40)
    data = report(client, days=1)
    assert data["days"][-1]["cost"] == 4.0
    assert data["value"] == 32.0
    events = client.get(f"spools/{spool['id']}/events").json()
    assert {e["data"].get("price") for e in events} == {0.02, 0.04}


def test_value_history_follows_events(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 600)
    shift(spool["id"], 3)
    data = report(client, days=5)
    values = [d["value"] for d in data["days"]]
    assert values == [0.0, 12.0, 12.0, 12.0, 12.0]
    assert data["days"][1]["grams"] == 400
    assert data["days"][-1]["grams"] == 0


def test_corrections_reduce_consumption(client):  # noqa: F811
    spool = stock(client)
    spool = weigh(client, spool, 700)
    weigh(client, spool, 750)
    assert report(client, days=1)["days"][-1]["grams"] == 250


def test_archived_and_unpriced_spools(client):  # noqa: F811
    spool = stock(client, price=None)
    weigh(client, spool, 900)
    data = report(client, days=1)
    assert data["totals"]["cost"] == 0
    assert data["totals"]["unpriced_grams"] == 100
    assert data["unpriced"] == 1


def test_archived_spool_leaves_value_history(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 1000, status="archived")
    assert report(client, days=2)["days"][0]["value"] == 0


def test_breakdown_runway_and_months(client):  # noqa: F811
    spool = stock(client, purchased=date.today().isoformat())
    weigh(client, spool, 700)
    data = report(client, days=30)
    material = data["breakdown"]["material"][0]
    assert material == {"key": "PLA", "grams": 300, "cost": 6.0}
    assert data["breakdown"]["product"][0]["color"] == "#112233"
    assert data["breakdown"]["printer"][0]["key"] is None
    runway = data["runway"][0]
    assert runway["per_day"] == 10.0
    assert runway["days"] == 70.0
    month = data["months"][-1]
    assert month["spent"] == 20.0
    assert month["used"] == 6.0
    assert len(data["months"]) == 12


def test_invalid_zone_falls_back(client):  # noqa: F811
    stock(client)
    assert client.get("costs", params={"tz": "Mars/Base"}).status_code == 200
    assert client.get("costs", params={"days": 0}).status_code == 422
    assert client.get("costs", params={"days": 367}).status_code == 422


def test_limits_keep_kwh_price(client):  # noqa: F811
    limits = {"grams": 100, "humidity": 4, "days": 30}
    assert client.put("limits", json={**limits, "kwh_price": 0.32}).status_code == 200
    assert client.put("limits", json=limits).json()["kwh_price"] == 0.32
    assert client.put("limits", json={**limits, "kwh_price": 11}).status_code == 422


def test_the_limits_an_overview_shows_can_be_saved_again(client):  # noqa: F811
    # The costs page sends the shown limits back together with the new price.
    for price in (0.3, 0.35):
        shown = client.get("overview").json()["limits"]
        response = client.put("limits", json={**shown, "kwh_price": price})
        assert response.status_code == 200
    assert client.get("costs").json()["kwh_price"] == 0.35


def test_job_costs_include_filament_and_energy(client):  # noqa: F811
    spool = stock(client)
    printer = {"name": "P1", "model": "P1S", "connection": "none", "watts": 150}
    pid = client.post("printers", json=printer).json()["id"]
    assert client.get("printers").json()["printers"][0]["watts"] == 150
    client.put(
        "limits", json={"grams": 100, "humidity": 4, "days": 30, "kwh_price": 0.4}
    )
    db = session()
    ended = m.utcnow().replace(microsecond=0)
    job = m.Job(
        printer_id=pid,
        name="Benchy",
        file="",
        task="",
        state="failed",
        booking="booked",
        started=ended - timedelta(hours=2),
        ended=ended,
        usage=[],
    )
    db.add(job)
    db.commit()
    used = {"usage": [{"spool_id": spool["id"], "grams": 50}]}
    corrected = client.put(f"jobs/{job.id}", json=used).json()
    assert corrected["filament"] == 1.0
    assert corrected["energy"] == 0.12
    assert corrected["cost"] == 1.12
    listed = client.get("jobs").json()[0]
    assert listed["cost"] == 1.12
    data = report(client, days=1)
    assert data["totals"]["energy"] == 0.12
    assert data["totals"]["failed"] == 1.12
    # A failed print counts under failed prints, not as the most expensive one.
    assert data["top_job"] is None
    assert data["breakdown"]["printer"][0]["key"] == "P1"


def test_job_cost_survives_price_change(client):  # noqa: F811
    spool = stock(client)
    db = session()
    printer = m.Printer(
        name="X",
        model="X",
        serial="none-x",
        host="",
        encrypted_code=b"",
        status="offline",
        firmware="",
        extruders=1,
    )
    db.add(printer)
    db.flush()
    job = m.Job(
        printer_id=printer.id,
        name="Cube",
        file="",
        task="",
        state="finished",
        booking="booked",
        ended=m.utcnow(),
        usage=[],
    )
    db.add(job)
    db.commit()
    client.put(
        f"jobs/{job.id}", json={"usage": [{"spool_id": spool["id"], "grams": 100}]}
    )
    weigh(client, client.get(f"spools/{spool['id']}").json(), 900, price=100)
    assert client.get("jobs").json()[0]["filament"] == 2.0


def test_today_costs_for_home_assistant(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 900)
    assert costs.today_costs(session()) == {"cost_today": 2.0, "cost_30d": 2.0}


def test_combined_weight_and_price_edit_keeps_old_price(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 900, price=100)
    assert report(client, days=1)["days"][-1]["cost"] == 2.0


def test_job_correction_keeps_first_price(client):  # noqa: F811
    spool = stock(client)
    pid = client.post(
        "printers", json={"name": "P", "model": "P", "connection": "none"}
    ).json()["id"]
    db = session()
    job = m.Job(
        printer_id=pid,
        name="Vase",
        file="",
        task="",
        state="finished",
        booking="booked",
        ended=m.utcnow(),
        usage=[],
    )
    db.add(job)
    db.commit()
    use = {"usage": [{"spool_id": spool["id"], "grams": 100}]}
    client.put(f"jobs/{job.id}", json=use)
    current = client.get(f"spools/{spool['id']}").json()
    weigh(client, current, current["remaining"], price=100)
    use["usage"][0]["grams"] = 120
    assert client.put(f"jobs/{job.id}", json=use).json()["filament"] == 2.4


def test_report_reuses_ledger_until_events_change(client, monkeypatch):  # noqa: F811
    spool = stock(client)
    calls = []
    original = costs.ledger
    monkeypatch.setattr(costs, "ledger", lambda *a: calls.append(1) or original(*a))
    report(client, days=1)
    report(client, days=7)
    assert len(calls) == 1
    weigh(client, spool, 900)
    assert report(client, days=1)["days"][-1]["grams"] == 100
    assert len(calls) == 2


def test_first_ams_estimate_is_a_calibration(client):  # noqa: F811
    spool = stock(client)
    db = session()
    row = db.get(m.Spool, spool["id"])
    for remaining in (620, 600):
        row.remaining = remaining
        db.add(
            m.Event(
                spool_id=row.id,
                kind="estimated",
                source="auto_rfid",
                data={"remaining": remaining, "price": 0.02},
            )
        )
        db.commit()
    data = report(client, days=1)
    assert data["days"][-1]["grams"] == 20
    assert data["value"] == 12.0


def test_the_ledger_is_kept_per_zone_and_survives_telemetry(client, monkeypatch):  # noqa: F811
    from zoneinfo import ZoneInfo

    from app import reports

    stock(client)
    built = []
    original = costs.ledger
    monkeypatch.setattr(
        costs, "ledger", lambda *a: built.append(a[1].key) or original(*a)
    )
    monkeypatch.setattr(costs, "_cache", {})
    db = session()
    spools = {s.id: s for s in db.scalars(select(m.Spool))}
    products = {p.id: p for p in db.scalars(select(m.Product))}
    berlin, utc = ZoneInfo("Europe/Berlin"), ZoneInfo("UTC")
    for zone in (berlin, utc, berlin):
        costs.cached_ledger(db, zone, spools, products)
    reports.changed()  # printer telemetry only
    costs.cached_ledger(db, utc, spools, products)
    assert built == ["Europe/Berlin", "UTC"]


def test_a_deleted_spool_still_counts_as_bought(client):  # noqa: F811
    spool = stock(client)
    weigh(client, spool, 700)
    assert client.delete(f"spools/{spool['id']}").status_code == 204
    month = report(client, days=30)["months"][-1]
    # The purchase stays next to the filament it printed.
    assert month["spent"] == 20.0 and month["used"] == 6.0


def test_the_most_expensive_print_is_a_finished_one():
    from types import SimpleNamespace as J

    jobs = [
        J(id=1, state="failed", name="F", usage=[]),
        J(id=2, state="finished", name="Ok", usage=[]),
    ]
    prices = {1: {"cost": 9.0}, 2: {"cost": 2.0}}
    assert costs.top_job(jobs, prices)["name"] == "Ok"
