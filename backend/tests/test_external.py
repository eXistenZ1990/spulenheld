"""External printers (Klipper, OctoPrint) over the spool API under /d/<code>."""

import json
from collections import deque
from io import BytesIO
from math import pi
from pathlib import Path
from zipfile import ZipFile

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import external, reports, schemas
from app import models as m
from app.db import database
from app.main import app

ROOT = "http://testserver/d/"
PLA_GRAMS_PER_MM = pi * (1.75 / 2) ** 2 / 1000 * 1.24


class Clock:
    def __init__(self) -> None:
        self.value = 1_000_000.0

    def __call__(self) -> float:
        return self.value


@pytest.fixture
def ext(client, monkeypatch):
    """Inventory with two spools and one external printer; returns helpers."""
    db = next(app.dependency_overrides[database]())
    engine = db.get_bind()
    monkeypatch.setattr(external, "engine", engine)
    # Every test database starts at printer 1 and spool 1.
    monkeypatch.setattr(external, "carry", {})
    clock = Clock()
    monkeypatch.setattr(external, "now", clock)
    touched: list[int] = []
    monkeypatch.setattr(external.refresh, "touch", lambda: touched.append(1))
    brand = client.post("brands", json={"name": "Acme", "tare": 200}).json()
    product = {
        "brand_id": brand["id"],
        "name": "Basic",
        "color_name": "Rot",
        "colors": ["#ff0000", "#00ff00"],
        "material": "PLA",
        "price": 20,
        "nozzle_min": 200,
        "bed_min": 60,
    }
    pid = client.post("products", json=product).json()["id"]
    loc = client.post("locations", json={"name": "Regal"}).json()["id"]
    spool = {
        "product_id": pid,
        "remaining": 1000,
        "initial": 1000,
        "tare": 200,
        "location_id": loc,
        "notes": "secret note",
        "supplier": "Shop",
        "batch": "LOT7",
        "nfc_id": "04AABBCC",
    }
    first = client.post("spools", json=spool).json()["id"]
    second = client.post("spools", json=dict(spool, nfc_id=None)).json()["id"]
    body = {"name": "Voron", "model": "Voron 2.4", "connection": "external"}
    printer = client.post("printers", json=body).json()["id"]

    def code(pid=printer):
        rows = client.get("printers").json()["printers"]
        return next(p for p in rows if p["id"] == pid)["external_code"]

    def url(path, c=None):
        return ROOT + (c or code()) + "/api/v1/" + path

    def events(sid):
        with Session(engine) as s:
            return list(
                s.scalars(select(m.Event).filter_by(spool_id=sid).order_by(m.Event.id))
            )

    return {
        "client": client,
        "spools": (first, second),
        "printer": printer,
        "product": pid,
        "code": code,
        "url": url,
        "events": events,
        "clock": clock,
        "touched": touched,
        "engine": engine,
    }


def editable(row: dict, **changes) -> dict:
    """A spool as the API returns it, cut down to what it accepts."""
    return {k: row[k] for k in schemas.Spool.model_fields} | changes


def ws_url(http: str) -> str:
    return http.replace("http://", "ws://", 1)


def use(ext, sid, c=None, **body):
    return ext["client"].put(ext["url"](f"spool/{sid}/use", c), json=body)


def test_external_printer_has_an_address_only_admins_see(ext):
    client = ext["client"]
    code = ext["code"]()
    assert len(code) == external.CODE_LENGTH
    row = client.get("printers").json()["printers"][0]
    assert (row["connection"], row["serial"]) == ("external", "")
    assert client.get(ext["url"]("info")).status_code == 200
    reader = {"username": "guest", "password": "testing-only-123"}
    assert client.post("users", json=dict(reader, role="reader")).status_code == 201
    client.post("logout")
    assert client.post("login", json=reader).status_code == 200
    assert client.get("printers").json()["printers"][0]["external_code"] is None
    assert client.post(f"printers/{ext['printer']}/address").status_code == 403


def test_new_address_replaces_the_old_one(ext):
    client, old = ext["client"], ext["code"]()
    fresh = client.post(f"printers/{ext['printer']}/address").json()["external_code"]
    assert fresh != old and fresh == ext["code"]()
    gone = client.get(ext["url"]("spool", old))
    assert (gone.status_code, gone.json()) == (404, {"message": "Unknown address"})
    assert client.get(ext["url"]("spool", fresh)).status_code == 200


def test_switching_away_from_external_ends_the_address(ext):
    client, old = ext["client"], ext["code"]()
    body = {"name": "Voron", "model": "Voron 2.4", "connection": "none"}
    assert client.put(f"printers/{ext['printer']}", json=body).status_code == 200
    assert ext["code"]() is None
    assert client.get(ext["url"]("info", old)).status_code == 404
    body["connection"] = "external"
    assert client.put(f"printers/{ext['printer']}", json=body).status_code == 200
    assert ext["code"]() not in (None, old)


def test_connected_printers_cannot_become_external(client):
    local = {
        "name": "X1",
        "model": "X1C",
        "host": "p.local",
        "serial": "SER1",
        "code": "12345678",
    }
    assert client.post("printers", json=local).status_code == 201
    pid = client.get("printers").json()["printers"][0]["id"]
    body = {"name": "X1", "model": "X1C", "connection": "external"}
    assert client.put(f"printers/{pid}", json=body).status_code == 409
    assert client.post(f"printers/{pid}/address").status_code == 409


def test_spools_hide_internal_fields_and_archived_spools(ext):
    client, (first, second) = ext["client"], ext["spools"]
    rows = client.get(ext["url"]("spool")).json()
    assert [r["id"] for r in rows] == [first, second]
    row = rows[0]
    text = json.dumps(row)
    for secret in ("secret note", "Shop", "LOT7", "04AABBCC"):
        assert secret not in text
    assert row["remaining_weight"] == 1000 and row["spool_weight"] == 200
    assert row["location"] == "Regal" and row["archived"] is False
    assert row["registered"].endswith("Z")
    assert row["remaining_length"] == pytest.approx(1000 / PLA_GRAMS_PER_MM, abs=0.1)
    fil = row["filament"]
    assert fil["name"] == "Basic Rot" and fil["material"] == "PLA"
    assert fil["color_hex"] == "FF0000" and fil["multi_color_hexes"] == "FF0000,00FF00"
    assert (fil["density"], fil["diameter"]) == (1.24, 1.75)
    assert fil["vendor"]["name"] == "Acme"
    assert fil["settings_extruder_temp"] == 200
    archived = editable(client.get(f"spools/{second}").json(), status="archived")
    assert client.put(f"spools/{second}", json=archived).status_code == 200
    assert [r["id"] for r in client.get(ext["url"]("spool")).json()] == [first]
    everything = client.get(ext["url"]("spool"), params={"allow_archived": "true"})
    assert [r["id"] for r in everything.json()] == [first, second]
    assert client.get(ext["url"](f"spool/{second}")).status_code == 404
    assert use(ext, second, use_weight=5).status_code == 404


def test_info_and_currency_match_what_clients_parse(ext):
    client = ext["client"]
    info = client.get(ext["url"]("info")).json()
    assert info["version"] == external.PROTOCOL_VERSION
    currency = client.get(ext["url"]("setting/currency")).json()
    assert json.loads(currency["value"]) == "EUR"


def test_length_is_booked_as_grams_in_one_phase(ext):
    sid = ext["spools"][0]
    assert use(ext, sid, use_length=1000).status_code == 200
    ext["clock"].value += 60
    answer = use(ext, sid, use_length=1000).json()
    grams = round(1000 * PLA_GRAMS_PER_MM, 2)
    assert answer["remaining_weight"] == pytest.approx(1000 - 2 * grams, abs=0.02)
    printed = [e for e in ext["events"](sid) if e.source == "external"]
    assert len(printed) == 1
    data = printed[0].data
    assert data["printer"] == ext["printer"] and printed[0].kind == "printed"
    assert data["grams"] == pytest.approx(2 * grams, abs=0.02)
    assert data["remaining"] == answer["remaining_weight"]
    assert data["price"] == pytest.approx(0.02)
    assert ext["touched"]


def test_a_pause_starts_a_new_phase(ext):
    sid = ext["spools"][0]
    use(ext, sid, use_weight=5)
    ext["clock"].value += external.PHASE_SECONDS
    use(ext, sid, use_weight=5)
    printed = [e for e in ext["events"](sid) if e.source == "external"]
    assert [e.data["grams"] for e in printed] == [5, 5]


def test_tool_changes_keep_phases_but_a_weighing_starts_a_new_one(ext):
    client, (first, second) = ext["client"], ext["spools"]
    for _ in range(3):
        use(ext, first, use_weight=5)
        use(ext, second, use_weight=5)
    for sid in (first, second):
        printed = [e for e in ext["events"](sid) if e.source == "external"]
        assert [e.data["grams"] for e in printed] == [15]
    row = editable(client.get(f"spools/{first}").json(), remaining=900)
    assert client.put(f"spools/{first}", json=row).status_code == 200
    use(ext, first, use_weight=5)
    events = ext["events"](first)
    assert events[-1].source == "external" and events[-1].data["grams"] == 5
    assert events[-1].data["remaining"] == 895


def test_two_printers_keep_separate_phases(ext):
    client, sid = ext["client"], ext["spools"][0]
    body = {"name": "Ender", "model": "Ender 3", "connection": "external"}
    other = client.post("printers", json=body).json()["id"]
    use(ext, sid, use_weight=1)
    use(ext, sid, ext["code"](other), use_weight=2)
    use(ext, sid, use_weight=3)
    printed = [e.data for e in ext["events"](sid) if e.source == "external"]
    assert [(d["printer"], d["grams"]) for d in printed] == [
        (ext["printer"], 1),
        (other, 2),
        (ext["printer"], 3),
    ]


def test_remaining_weight_stops_at_zero(ext):
    sid = ext["spools"][0]
    assert use(ext, sid, use_weight=4000).json()["remaining_weight"] == 0
    printed = [e for e in ext["events"](sid) if e.source == "external"]
    assert printed[0].data["grams"] == 1000


def test_missing_density_or_diameter_falls_back_to_pla():
    product = m.Product(id=99, diameter=0.0, density=float("nan"))
    assert external.filament_shape(product) == (1.75, 1.24)
    usage = external.Usage(use_length=1000)
    assert external.grams_of(usage, product) == pytest.approx(1000 * PLA_GRAMS_PER_MM)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"use_length": 10, "use_weight": 1},
        {"use_weight": -1},
        {"use_weight": 0},
        {"use_length": "a lot"},
    ],
)
def test_invalid_usage_is_refused(ext, body):
    answer = use(ext, ext["spools"][0], **body)
    assert answer.status_code == 422 and "message" in answer.json()
    assert ext["client"].get(f"spools/{ext['spools'][0]}").json()["remaining"] == 1000


def test_infinite_or_oversized_bodies_are_refused(ext):
    url = ext["url"](f"spool/{ext['spools'][0]}/use")
    infinite = ext["client"].put(url, content=b'{"use_weight": Infinity}')
    assert infinite.status_code == 422
    huge = ext["client"].put(url, content=b'{"use_length": 1}' + b" " * 5000)
    assert huge.status_code == 413


def test_large_accumulated_reports_are_clamped_not_refused(ext):
    # Moonraker resends refused amounts forever and keeps adding to them.
    answer = use(ext, ext["spools"][0], use_length=1e9)
    assert (answer.status_code, answer.json()["remaining_weight"]) == (200, 0)
    # A spool used up is marked empty, but the printer may keep reporting it.
    spool = ext["client"].get(ext["url"](f"spool/{ext['spools'][0]}")).json()
    assert spool["id"] == ext["spools"][0]
    with Session(ext["engine"]) as s:
        assert s.get(m.Spool, ext["spools"][0]).status == "empty"


def test_only_reading_and_booking_are_allowed(ext):
    client, sid = ext["client"], ext["spools"][0]
    assert client.post(ext["url"]("spool"), json={}).status_code == 405
    assert client.delete(ext["url"](f"spool/{sid}")).status_code == 405
    assert client.patch(ext["url"](f"spool/{sid}"), json={}).status_code == 405
    assert client.get(ext["url"]("vendor")).status_code == 404
    assert client.get(ext["url"]("spool/999")).status_code == 404
    assert use(ext, 999, use_weight=1).status_code == 404
    assert client.get(ROOT + "nothere/api/v1/spool").status_code == 404


def test_bookings_are_rate_limited(ext):
    sid = ext["spools"][0]
    codes = [use(ext, sid, use_weight=1).status_code for _ in range(12)]
    assert 429 in codes
    assert codes[: external.RATE_PER_SECOND] == [200] * external.RATE_PER_SECOND


def test_rate_window_slides():
    rate = external.Rate(2)
    assert rate.allow("a", 0.0) and rate.allow("a", 0.1)
    assert not rate.allow("a", 0.5)
    assert rate.allow("b", 0.5)
    assert rate.allow("a", 1.05)


def test_refresh_shows_the_first_change_at_once_and_the_rest_later():
    refresh = external.Refresh(60)
    before = reports.version
    refresh.touch()
    assert reports.version == before + 1
    refresh.touch()
    refresh.touch()
    assert reports.version == before + 1 and refresh.timer is not None
    refresh.fire()
    assert reports.version == before + 2 and refresh.timer is None
    refresh.touch()
    refresh.fire()
    assert reports.version == before + 3


def test_costs_name_the_external_printer(ext):
    use(ext, ext["spools"][0], use_weight=50)
    printers = ext["client"].get("costs", params={"days": 7}).json()["breakdown"]
    assert printers["printer"] == [{"key": "Voron", "grams": 50, "cost": 1.0}]


def test_websocket_sends_updated_and_deleted_spools(ext):
    client, (first, second) = ext["client"], ext["spools"]
    with client.websocket_connect(ws_url(ext["url"]("spool"))) as ws:
        row = editable(client.get(f"spools/{first}").json(), remaining=700)
        assert client.put(f"spools/{first}", json=row).status_code == 200
        message = ws.receive_json()
        assert (message["type"], message["resource"]) == ("updated", "spool")
        assert message["payload"]["remaining_weight"] == 700
        row = editable(client.get(f"spools/{second}").json(), status="archived")
        assert client.put(f"spools/{second}", json=row).status_code == 200
        message = ws.receive_json()
        assert (message["type"], message["payload"]["id"]) == ("deleted", second)


def test_websocket_refuses_unknown_addresses_and_too_many_peers(ext):
    from starlette.websockets import WebSocketDisconnect

    client = ext["client"]
    unknown = ws_url(ROOT + "nothere/api/v1/")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(unknown) as ws:
        ws.receive_json()
    code = ext["code"]()
    for _ in range(external.SOCKETS_PER_CODE):
        assert external.sockets.enter(code)
    try:
        full = ws_url(ext["url"]("", code))
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(full) as ws:
            ws.receive_json()
    finally:
        for _ in range(external.SOCKETS_PER_CODE):
            external.sockets.leave(code)
    assert code not in external.sockets.open


def test_backups_keep_the_address_and_older_ones_restore_without(ext):
    from app import backups

    client, code = ext["client"], ext["code"]()
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=raw, headers=headers).status_code == 200
    client.post("login", json={"username": "admin", "password": "testing-only-123"})
    assert ext["code"]() == code
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    for row in obj["tables"]["printers"]:
        del row["external_code"]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    older = backups.cipher().encrypt(buf.getvalue())
    assert client.post("restore", content=older, headers=headers).status_code == 200
    client.post("login", json={"username": "admin", "password": "testing-only-123"})
    assert ext["code"]() is None


CONTRACT = json.loads(
    (Path(__file__).parent / "fixtures" / "external_clients.json").read_text(
        encoding="utf-8"
    )
)


def check_spool(row: dict) -> None:
    need = CONTRACT["required"]
    assert set(need["spool"]) <= row.keys()
    assert set(need["filament"]) <= row["filament"].keys()
    assert set(need["vendor"]) <= row["filament"]["vendor"].keys()


def test_recorded_client_calls_get_the_answers_they_read(ext):
    client, sid = ext["client"], ext["spools"][0]
    base = ROOT + ext["code"]() + "/api"
    for call in CONTRACT["calls"]:
        path = base + call["path"].replace("{spool}", str(sid))
        answer = client.request(call["method"], path, json=call.get("body"))
        assert answer.status_code == call["status"], call
        shape, body = call.get("shape"), answer.json()
        if shape == "spool":
            check_spool(body)
        elif shape == "spools":
            assert body and all(check_spool(row) is None for row in body)
        elif shape:
            assert set(CONTRACT["required"][shape]) <= body.keys(), call
    for weight, socket in enumerate(CONTRACT["websockets"], start=500):
        with client.websocket_connect(ws_url(base + socket["path"])) as ws:
            row = editable(client.get(f"spools/{sid}").json(), remaining=weight)
            assert client.put(f"spools/{sid}", json=row).status_code == 200
            assert ws.receive_json()["resource"] == "spool"


def test_tiny_reports_add_up_instead_of_rounding_away(ext):
    sid = ext["spools"][0]
    for _ in range(10):
        assert use(ext, sid, use_length=1).status_code == 200
    remaining = ext["client"].get(f"spools/{sid}").json()["remaining"]
    assert remaining == pytest.approx(1000 - 10 * PLA_GRAMS_PER_MM, abs=0.01)
    assert remaining < 1000


def test_reports_below_the_resolution_write_no_event(ext):
    sid = ext["spools"][0]
    assert use(ext, sid, use_weight=0.004).status_code == 200
    assert [e for e in ext["events"](sid) if e.source == "external"] == []


def test_a_phase_ends_with_the_hour(ext):
    sid = ext["spools"][0]
    ext["clock"].value = 3600 * 1000 - 30
    use(ext, sid, use_weight=1)
    ext["clock"].value += 60
    use(ext, sid, use_weight=1)
    printed = [e for e in ext["events"](sid) if e.source == "external"]
    assert [e.data["grams"] for e in printed] == [1, 1]


def test_malformed_codes_are_refused_before_they_are_counted(ext):
    client = ext["client"]
    before = len(external.rate.calls)
    for n in range(5):
        url = ROOT + f"Bad-Code-{n}/api/v1/spool/1/use"
        assert client.put(url, json={"use_weight": 1}).status_code == 404
    assert len(external.rate.calls) == before


def test_rate_keys_are_dropped_and_capped(monkeypatch):
    monkeypatch.setattr(external, "RATE_KEYS", 3)
    rate = external.Rate(1)
    for n in range(10):
        assert rate.allow(f"k{n}", float(n))
    assert len(rate.calls) <= 3
    # A key whose window has passed is dropped when it is next seen.
    assert rate.allow("k9", 20.0) and rate.calls["k9"] == deque([(20.0, 1.0)])
    assert not rate.allow("k9", 20.5)
    assert len(rate.calls) <= 3


def test_usage_beyond_the_hourly_budget_is_dropped(ext, monkeypatch):
    monkeypatch.setattr(external, "budget", external.Rate(10, 3600))
    sid = ext["spools"][0]
    assert use(ext, sid, use_weight=8).status_code == 200
    # Answered with 200 so Moonraker does not resend a growing amount.
    assert use(ext, sid, use_weight=5).status_code == 200
    assert use(ext, sid, use_weight=5).status_code == 200
    assert ext["client"].get(f"spools/{sid}").json()["remaining"] == 990


def test_new_phases_per_address_are_limited_without_losing_usage(ext, monkeypatch):
    monkeypatch.setattr(external, "phases", external.Rate(2, 3600))
    sid, key = ext["spools"][0], (ext["printer"], ext["spools"][0])
    budget = external.budget.room(ext["code"](), 0)
    assert use(ext, sid, use_weight=1.005).status_code == 200
    ext["clock"].value += external.PHASE_SECONDS
    assert use(ext, sid, use_weight=1).status_code == 200
    ext["clock"].value += external.PHASE_SECONDS
    assert use(ext, sid, use_weight=1).status_code == 429
    assert ext["client"].get(f"spools/{sid}").json()["remaining"] == 998
    assert external.carry[key] == pytest.approx(0.005)
    assert external.budget.room(ext["code"](), 0) == pytest.approx(budget - 2)


def test_a_clock_running_backwards_starts_a_new_phase(ext):
    sid = ext["spools"][0]
    use(ext, sid, use_weight=1)
    ext["clock"].value -= 10
    use(ext, sid, use_weight=1)
    printed = [e for e in ext["events"](sid) if e.source == "external"]
    assert [e.data["grams"] for e in printed] == [1, 1]


def test_a_stale_spool_form_keeps_usage_booked_meanwhile(ext):
    client, sid = ext["client"], ext["spools"][0]
    loaded = client.get(f"spools/{sid}").json()
    use(ext, sid, use_weight=10)
    form = editable(loaded, notes="moved", loaded_remaining=1000)
    saved = client.put(f"spools/{sid}", json=form).json()
    assert (saved["remaining"], saved["notes"]) == (990, "moved")
    assert "weighed" not in [e.kind for e in ext["events"](sid)]
    weighed = editable(loaded, remaining=950, loaded_remaining=1000)
    assert client.put(f"spools/{sid}", json=weighed).json()["remaining"] == 950


def test_deleted_printers_keep_their_name_and_free_their_id(ext):
    client, sid = ext["client"], ext["spools"][0]
    use(ext, sid, use_weight=1.005)
    assert (ext["printer"], sid) in external.carry
    assert client.delete(f"printers/{ext['printer']}").status_code == 204
    assert (ext["printer"], sid) not in external.carry
    data = next(e.data for e in ext["events"](sid) if e.source == "external")
    assert (data["printer"], data["printer_name"]) == (None, "Voron")
    printers = client.get("costs", params={"days": 7}).json()["breakdown"]["printer"]
    assert printers[0]["key"] == "Voron"


def test_costs_follow_a_phase_without_a_version_change(ext):
    sid = ext["spools"][0]
    use(ext, sid, use_weight=50)
    costs = ext["client"].get("costs", params={"days": 7}).json()
    assert costs["totals"]["grams"] == 50
    use(ext, sid, use_weight=25)
    costs = ext["client"].get("costs", params={"days": 7}).json()
    assert costs["totals"]["grams"] == 75


def test_refused_websockets_never_load_the_inventory(ext, monkeypatch):
    from starlette.websockets import WebSocketDisconnect

    loads: list[str] = []
    monkeypatch.setattr(external, "state", lambda code: loads.append(code) or {})
    code = ext["code"]()
    for _ in range(external.SOCKETS_PER_CODE):
        assert external.sockets.enter(code)
    try:
        full = ws_url(ext["url"]("", code))
        with (
            pytest.raises(WebSocketDisconnect),
            ext["client"].websocket_connect(full) as ws,
        ):
            ws.receive_json()
    finally:
        for _ in range(external.SOCKETS_PER_CODE):
            external.sockets.leave(code)
    assert loads == []


def test_huge_spool_numbers_are_unknown(ext):
    big = 10**20
    assert ext["client"].get(ext["url"](f"spool/{big}")).status_code == 404
    assert use(ext, big, use_weight=1).status_code == 404


def test_addresses_are_masked_in_server_logs():
    import logging

    record = logging.LogRecord(
        "uvicorn.access",
        20,
        "",
        0,
        '%s - "%s %s"',
        ("1.2.3.4", "PUT", "/d/abc234defg/api/v1/spool/1/use"),
        None,
    )
    assert external.Redact().filter(record)
    assert record.getMessage() == '1.2.3.4 - "PUT /d/***/api/v1/spool/1/use"'


def test_binary_websocket_frames_are_ignored(ext):
    client, sid = ext["client"], ext["spools"][0]
    with client.websocket_connect(ws_url(ext["url"]("spool"))) as ws:
        ws.send_bytes(b"\x00")
        row = editable(client.get(f"spools/{sid}").json(), remaining=600)
        assert client.put(f"spools/{sid}", json=row).status_code == 200
        assert ws.receive_json()["payload"]["remaining_weight"] == 600
    assert ext["code"]() not in external.sockets.open


def test_admins_see_whether_the_printer_reports(ext, monkeypatch):
    def link():
        rows = ext["client"].get("printers").json()["printers"]
        return next(p for p in rows if p["id"] == ext["printer"])["external_link"]

    assert link() == {"connected": False, "last": None, "base": None}
    use(ext, ext["spools"][0], use_weight=2)
    assert link()["last"] is not None
    monkeypatch.setenv("PUBLIC_URL", "https://spulen.example/")
    assert link()["base"] == "https://spulen.example"
