import json
import smtplib
import sqlite3
import threading
import time
import urllib.error
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from test_api import client  # noqa: F401 - shared fixture

from app import notify
from app.db import database
from app.main import app


@pytest.fixture
def inbox():
    received = []
    status = {"code": 204}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.path, dict(self.headers), body))
            code = status.get(self.path, status["code"])
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "http://127.0.0.1:1/elsewhere")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", received, status
    server.shutdown()
    server.server_close()


def check():
    sessions = app.dependency_overrides[database]()
    try:
        return notify.check(next(sessions))
    finally:
        sessions.close()


def stock(client, remaining):  # noqa: F811
    client.post("brands", json={"name": "B"})
    client.post(
        "products",
        json={"name": "Basic", "brand_id": 1, "material": "PLA", "colors": ["#AABBCC"]},
    )
    spool = {"product_id": 1, "initial": 1000, "tare": 200, "remaining": remaining}
    assert client.post("spools", json=spool).status_code == 201
    return spool


def test_new_alerts_reach_every_channel_once(client, inbox):  # noqa: F811
    url, received, _ = inbox
    hook = {"kind": "webhook", "name": "Hook", "target": url + "/hook", "secret": "tok"}
    assert client.post("channels", json=hook).status_code == 201
    ntfy = {"kind": "ntfy", "name": "Phone", "target": url + "/spulen"}
    assert client.post("channels", json=ntfy).status_code == 201
    listed = client.get("channels")
    assert "tok" not in listed.text
    assert listed.json()["channels"][0]["secret"] is True
    spool = stock(client, 50)

    assert check() == 1
    paths = {path: (headers, body) for path, headers, body in received}
    headers, body = paths["/hook"]
    assert headers["Authorization"] == "Bearer tok"
    payload = json.loads(body)
    assert payload["alerts"][0]["key"] == "low:1"
    assert "S-0001 PLA Basic" in payload["message"]
    headers, body = paths["/spulen"]
    assert headers["Title"] == "Spulenheld: neue Warnungen"
    assert "fast leer" in body.decode()

    assert check() == 0
    assert len(received) == 2
    client.put("spools/1", json={**spool, "remaining": 600})
    assert check() == 0
    client.put("spools/1", json={**spool, "remaining": 40})
    assert check() == 1
    assert len(received) == 4


def test_failed_delivery_is_retried(client, inbox):  # noqa: F811
    url, received, status = inbox
    status["code"] = 500
    client.post("channels", json={"kind": "webhook", "name": "H", "target": url})
    stock(client, 10)
    assert check() == 0
    assert client.get("channels").json()["channels"][0]["status"] == "refused"
    status["code"] = 302
    assert check() == 0
    status["code"] = 200
    assert check() == 1
    assert len(received) == 3


def test_channel_validation_and_test_message(client, inbox, monkeypatch):  # noqa: F811
    url, received, _ = inbox
    for target in ("ftp://x/y", "https://user:pw@host/x", "not a url"):
        bad = {"kind": "webhook", "name": "X", "target": target}
        assert client.post("channels", json=bad).status_code == 422
    bad = {"kind": "email", "name": "X", "target": "a@b.c, d@e.f"}
    assert client.post("channels", json=bad).status_code == 422

    created = client.post(
        "channels", json={"kind": "email", "name": "Mail", "target": "me@example.com"}
    ).json()
    result = client.post(f"channels/{created['id']}/test").json()
    assert result["ok"] is False and result["status"] == "error"

    sent = []

    class SMTP:
        def __init__(self, host, port, timeout):
            sent.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, context):
            sent.append("tls")

        def login(self, user, password):
            sent.append(user)

        def send_message(self, msg):
            sent.append(msg["To"])

    monkeypatch.setattr(notify.smtplib, "SMTP", SMTP)
    monkeypatch.setenv("SMTP_HOST", "mail.example.com")
    monkeypatch.setenv("SMTP_USER", "bot")
    assert client.post(f"channels/{created['id']}/test").json()["ok"] is True
    assert sent == [("mail.example.com", 587), "tls", "bot", "me@example.com"]

    hook = client.post(
        "channels", json={"kind": "webhook", "name": "H", "target": url}
    ).json()
    disabled = {"kind": "webhook", "name": "H2", "target": url, "enabled": False}
    assert client.put(f"channels/{hook['id']}", json=disabled).status_code == 200
    assert check() == 0
    assert client.delete(f"channels/{hook['id']}").status_code == 204
    assert client.delete(f"channels/{hook['id']}").status_code == 404
    assert received == []


def test_a_failed_channel_still_gets_the_alert_later(client, inbox):  # noqa: F811
    url, received, status = inbox
    status["/down"] = 503
    client.post(
        "channels", json={"kind": "webhook", "name": "Up", "target": url + "/up"}
    )
    client.post(
        "channels", json={"kind": "webhook", "name": "Down", "target": url + "/down"}
    )
    stock(client, 10)
    assert check() == 1
    assert [path for path, _, _ in received] == ["/up", "/down"]
    status["/down"] = 204
    assert check() == 1
    assert [path for path, _, _ in received] == ["/up", "/down", "/down"]
    assert check() == 0
    channels = client.get("channels").json()["channels"]
    client.delete(f"channels/{channels[1]['id']}")
    sessions = app.dependency_overrides[database]()
    try:
        keys = [n.key for n in next(sessions).query(notify.m.Notice)]
    finally:
        sessions.close()
    assert keys == [f"{channels[0]['id']}:low:1"]


def test_wake_runs_a_check_before_the_interval(monkeypatch):
    monkeypatch.setenv("NOTIFY_SECONDS", "3600")
    checked = threading.Event()
    monkeypatch.setattr(notify, "check", lambda db: checked.set())
    stop = threading.Event()
    worker = threading.Thread(target=notify.loop, args=(stop,), daemon=True)
    worker.start()
    notify.wake()
    try:
        assert checked.wait(5)
    finally:
        stop.set()
        notify.wake()
        worker.join(5)
    assert not worker.is_alive()


def humid_unit(level, status="online"):
    """A printer with one AMS at the given humidity level; returns their ids."""
    sessions = app.dependency_overrides[database]()
    db = next(sessions)
    try:
        printer = notify.m.Printer(
            name="X1",
            serial="S1",
            host="x1.local",
            model="X1C",
            extruders=1,
            status=status,
            firmware="",
        )
        printer.set_code("unused-code")
        db.add(printer)
        db.flush()
        unit = notify.m.Ams(
            printer_id=printer.id, kind="AMS", unit_index=0, humidity=level
        )
        db.add(unit)
        db.commit()
        return printer.id, unit.id
    finally:
        sessions.close()


def change(model, key, **values):
    sessions = app.dependency_overrides[database]()
    db = next(sessions)
    try:
        row = db.get(model, key)
        for name, value in values.items():
            setattr(row, name, value)
        db.commit()
    finally:
        sessions.close()


def test_humid_alerts_survive_a_printer_switched_off(client, inbox):  # noqa: F811
    url, received, _ = inbox
    client.post("channels", json={"kind": "webhook", "name": "H", "target": url})
    printer, unit = humid_unit(5)
    assert check() == 1
    # Switched off at night: the reading is stale, the alert is not repeated.
    change(notify.m.Printer, printer, status="offline")
    assert check() == 0
    change(notify.m.Ams, unit, humidity=None)
    assert check() == 0
    change(notify.m.Printer, printer, status="online")
    change(notify.m.Ams, unit, humidity=5)
    assert check() == 0
    assert len(received) == 1
    # A known reading below the limit resolves it, so it is sent again later.
    change(notify.m.Ams, unit, humidity=2)
    assert check() == 0
    change(notify.m.Ams, unit, humidity=5)
    assert check() == 1
    assert len(received) == 2


@pytest.mark.parametrize("value", ["tls", "STARTTLS ", "Ssl", "plain", ""])
def test_smtp_security_is_normalized_or_refused(monkeypatch, value):
    opened = []

    class SMTP:
        def __init__(self, host, port, timeout, context=None):
            opened.append(("ssl" if context else "plain", port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, context):
            opened.append("tls")

        def login(self, user, password):
            pass

        def send_message(self, msg):
            pass

    monkeypatch.setattr(notify.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", SMTP)
    monkeypatch.setenv("SMTP_HOST", "mail.example.com")
    monkeypatch.setenv("SMTP_USER", "bot")
    monkeypatch.setenv("SMTP_SECURITY", value)
    expected = {
        "STARTTLS ": [("plain", 587), "tls"],
        "Ssl": [("ssl", 465)],
        "": [("plain", 587), "tls"],
    }
    if value in expected:
        notify.mail("me@example.com", "t", "x")
        assert opened == expected[value]
    else:
        with pytest.raises(ValueError, match="SMTP_SECURITY"):
            notify.mail("me@example.com", "t", "x")
        assert opened == []


@pytest.mark.parametrize(
    ("value", "seconds"),
    [("30", 30), ("", 60), ("soon", 60), ("0", 0), ("-5", 0), (" 15 ", 15)],
)
def test_notify_seconds_are_validated(monkeypatch, value, seconds):
    monkeypatch.setenv("NOTIFY_SECONDS", value)
    assert notify.interval() == seconds


def test_a_disabled_interval_ends_the_loop(monkeypatch):
    monkeypatch.setenv("NOTIFY_SECONDS", "-5")
    checked = []
    monkeypatch.setattr(notify, "check", checked.append)
    stop = threading.Event()
    worker = threading.Thread(target=notify.loop, args=(stop,), daemon=True)
    worker.start()
    worker.join(1)
    stop.set()
    notify.wake()
    worker.join(5)
    assert checked == []


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (smtplib.SMTPAuthenticationError(535, b"no"), "auth"),
        (urllib.error.HTTPError("u", 401, "no", None, None), "auth"),
        (urllib.error.HTTPError("u", 500, "no", None, None), "refused"),
        (urllib.error.URLError("down"), "unreachable"),
        (ConnectionRefusedError(), "unreachable"),
        (TimeoutError(), "timeout"),
        (ValueError("SMTP_SECURITY"), "config"),
        (RuntimeError("x"), "error"),
    ],
)
def test_channel_failures_are_named_by_kind(error, kind):
    assert notify.failure(error) == kind


def hooks(client, url, *names):  # noqa: F811
    for name in names:
        body = {"kind": "webhook", "name": name, "target": f"{url}/{name}"}
        assert client.post("channels", json=body).status_code == 201


def test_deliveries_leave_the_database_free_for_saves(client, inbox, monkeypatch):  # noqa: F811
    url, _, _ = inbox
    hooks(client, url, "a", "b")
    spool = stock(client, 50)
    assert check() == 1
    # Spool 1 is refilled and spool 2 runs low: one notice goes, one comes.
    client.put("spools/1", json={**spool, "remaining": 900})
    client.post("spools", json=spool)
    saved = []

    def deliver(channel, title, items):
        # SQLite would refuse this at once if the check still held its lock.
        with sqlite3.connect(database_file(), timeout=0) as other:
            other.execute("UPDATE brands SET name = name")
        saved.append(channel.name)

    monkeypatch.setattr(notify, "deliver", deliver)
    assert check() == 1
    assert saved == ["a", "b"]


def database_file():
    sessions = app.dependency_overrides[database]()
    try:
        return next(sessions).get_bind().url.database
    finally:
        sessions.close()


def test_a_channel_deleted_during_delivery_repeats_nothing(client, inbox, monkeypatch):  # noqa: F811
    url, _, _ = inbox
    hooks(client, url, "a", "b", "c")
    stock(client, 50)
    calls = []

    def deliver(channel, title, items):
        calls.append(channel.name)
        if channel.name == "b":
            with sqlite3.connect(database_file(), timeout=0) as other:
                other.execute("DELETE FROM channels WHERE name = 'b'")

    monkeypatch.setattr(notify, "deliver", deliver)
    assert check() == 1
    assert check() == 0
    assert calls == ["a", "b", "c"]


def test_shop_alerts_survive_a_shop_outage(client, inbox, monkeypatch):  # noqa: F811
    url, received, _ = inbox
    monkeypatch.setenv("BAMBU_SHOP", "1")
    hooks(client, url, "a")
    now = notify.m.utcnow()
    row = {"name": "Green", "price": 1500, "available": True, "back": time.time()}
    cache = notify.m.ShopCache(id=1, offers={"12345": row}, checked=now, errors=0)
    watch = notify.m.ShopWatch(sku="12345", name="Green", target=1600, restock=True)
    sessions = app.dependency_overrides[database]()
    db = next(sessions)
    db.add_all([cache, watch])
    db.commit()
    sessions.close()
    assert check() == 2
    # Prices older than eight hours are neither sent nor taken as resolved.
    change(notify.m.ShopCache, 1, checked=now - timedelta(hours=9))
    assert check() == 0
    change(notify.m.ShopCache, 1, checked=now)
    assert check() == 0
    # A higher price resolves the alert, so the next drop is news again.
    change(notify.m.ShopCache, 1, offers={"12345": {**row, "price": 1900}})
    assert check() == 0
    change(notify.m.ShopCache, 1, offers={"12345": row})
    assert check() == 1
    assert len(received) == 2
