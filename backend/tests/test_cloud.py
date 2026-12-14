import io
import json
import threading
import time
import urllib.error

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app import cloud, cloudaccounts, cloudlink, consumption, ingest
from app import models as m
from app.db import Base

REPORT = {
    "print": {
        "ams": {
            "ams": [
                {
                    "id": "0",
                    "humidity": "3",
                    "temp": "24.5",
                    "tray": [{"id": "0", "tray_type": "PLA", "tray_color": "FF0000FF"}],
                }
            ],
            "tray_now": "255",
        }
    }
}


# --- HTTP client -----------------------------------------------------------


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def fake_http(monkeypatch, answers):
    """answers: list of (status, body dict, headers). Records every request."""
    sent = []

    def urlopen(request, timeout):
        sent.append((request.full_url, json.loads(request.data or b"null")))
        status, body, headers = answers.pop(0)
        if status >= 400:
            raise urllib.error.HTTPError(
                request.full_url, status, "x", headers, io.BytesIO()
            )
        return Reply(json.dumps(body).encode())

    monkeypatch.setattr(cloud, "urlopen", urlopen)
    return sent


def test_login_requests_email_code_then_finishes_with_code(monkeypatch):
    sent = fake_http(
        monkeypatch,
        [
            (200, {"loginType": "verifyCode"}, {}),
            (200, {}, {}),
            (200, {"accessToken": "a", "refreshToken": "r", "expiresIn": 60}, {}),
        ],
    )
    with pytest.raises(cloud.CloudError) as error:
        cloud.login("eu", "me@example.com", password="pw")
    assert error.value.kind == "code"
    assert sent[1][0].endswith("/sendemail/code")
    tokens = cloud.login("eu", "me@example.com", code="123456")
    assert (tokens.access, tokens.refresh) == ("a", "r")
    assert sent[2][1] == {"account": "me@example.com", "code": "123456"}
    assert all(url.startswith("https://api.bambulab.com/") for url, _ in sent)


def test_rate_limits_and_lockouts_become_blocked_with_retry(monkeypatch):
    fake_http(monkeypatch, [(429, {}, {"Retry-After": "900"}), (403, {}, {})])
    for _ in range(2):
        with pytest.raises(cloud.CloudError) as error:
            cloud.login("eu", "me@example.com", password="pw")
        assert error.value.kind == "blocked"
        assert error.value.retry_after == 900


def test_mqtt_user_prefers_token_claims():
    payload = json.dumps({"username": "u_42"}).encode()
    import base64

    claim = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    assert cloud.mqtt_user("eu", f"h.{claim}.s") == "u_42"


def test_china_region_uses_its_own_hosts(monkeypatch):
    monkeypatch.delenv("BAMBU_MQTT_HOST", raising=False)
    assert cloud.broker("cn") == "cn.mqtt.bambulab.com"
    assert cloud.api_url("cn") == "https://api.bambulab.cn"


# --- API -------------------------------------------------------------------


@pytest.fixture
def api(client, monkeypatch):
    monkeypatch.setattr(cloudaccounts, "attempts", {})
    calls = []

    def login(region, email, password="", code=""):
        calls.append((email, bool(password), code))
        if not code:
            raise cloud.CloudError("code")
        return cloud.Tokens("access-secret", "refresh-secret", 2e9)

    monkeypatch.setattr(cloud, "login", login)
    monkeypatch.setattr(cloud, "mqtt_user", lambda region, token: "u_7")
    return calls


def test_cloud_login_and_printer_setup(client, api, monkeypatch):
    body = {"email": "Me@Example.com", "password": "pw", "region": "eu"}
    reply = client.post("cloud/accounts", json=body)
    assert reply.status_code == 202 and reply.json() == {"code_required": True}
    # The emailed code may follow right away; only repeats of a step are throttled.
    reply = client.post("cloud/accounts", json={**body, "password": "", "code": "1234"})
    assert reply.status_code == 201
    listed = client.get("cloud/accounts").text
    assert "secret" not in listed and "me@example.com" in listed

    printer = {"name": "P1S", "model": "P1S", "serial": "01P", "connection": "cloud"}
    assert client.post("printers", json=printer).status_code == 422
    printer["account_id"] = 1
    assert client.post("printers", json=printer).status_code == 201
    state = client.get("printers").json()["printers"][0]
    assert state["connection"] == "cloud" and state["host"] == ""
    assert state["files"] is False and state["cloud"]["status"] == "connecting"
    assert client.delete("cloud/accounts/1").status_code == 409
    local = dict(printer, connection="local", host="10.0.0.5")
    assert client.put("printers/1", json=local).status_code == 422
    assert (
        client.put("printers/1", json=dict(local, code="12345678")).status_code == 200
    )
    assert client.get("printers").json()["printers"][0]["account_id"] is None
    assert client.delete("cloud/accounts/1").status_code == 204


def test_login_attempts_are_throttled(client, api):
    body = {"email": "me@example.com", "password": "pw"}
    assert client.post("cloud/accounts", json=body).status_code == 202
    reply = client.post("cloud/accounts", json=body)
    assert reply.status_code == 429 and reply.json()["detail"] == "cloud_wait"
    assert len(api) == 1


def test_cloud_accounts_are_admin_only(client, api):
    user = {"username": "viewer", "password": "testing-only-123"}
    client.post("users", json=dict(user, role="user"))
    client.post("login", json=user)
    assert client.get("cloud/accounts").status_code == 403
    assert client.post("cloud/accounts", json={"email": "a@b.c"}).status_code == 403


# --- worker ----------------------------------------------------------------


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "w" * 40)
    engine = create_engine(f"sqlite:///{tmp_path / 'cloud.db'}")

    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    for module in (cloudlink, ingest, consumption):
        monkeypatch.setattr(module, "engine", engine)
    monkeypatch.setattr(cloudlink, "last_push", {})
    monkeypatch.setattr(cloudlink, "FIRST_DELAY", 0.01)
    monkeypatch.setattr(cloud, "BLOCK_SECONDS", 0.01)
    monkeypatch.setattr(cloudlink.random, "uniform", lambda a, b: 1.0)
    with Session(engine) as db:
        account = m.CloudAccount(
            email="me@example.com",
            region="eu",
            username="u_7",
            client_id="spulenheld_test",
            revision=1,
            status="connecting",
            message="",
        )
        account.set_tokens("token", "refresh", 4e9)
        db.add(account)
        db.flush()
        for serial in ("A", "B"):
            p = m.Printer(
                name=serial,
                model="P1S",
                serial=serial,
                host="",
                status="offline",
                firmware="",
                extruders=1,
                connection="cloud",
                account_id=account.id,
                files=False,
                revision=1,
            )
            p.set_code("")
            db.add(p)
        db.commit()
    return engine


class Reason:
    def __init__(self, value):
        self.value = value
        self.is_failure = value != 0


class Message:
    def __init__(self, topic, payload):
        self.topic, self.payload = topic, payload


class FakeBroker:
    """Each session: connect with a reason code, deliver messages, drop."""

    def __init__(self, sessions, stop):
        self.sessions, self.stop = sessions, stop
        self.published, self.subscribed, self.users, self.ids = [], [], [], []

    def __call__(self, client_id):
        self.ids.append(client_id)
        broker = self
        reason, messages = self.sessions.pop(0) if self.sessions else (0, [])
        if not self.sessions:
            self.stop.set()

        class Client:
            on_connect = on_message = None
            connect_timeout = 0
            steps = 0

            def username_pw_set(self, user, token):
                broker.users.append((user, token))

            def tls_set_context(self, ctx):
                assert ctx.verify_mode.name == "CERT_REQUIRED"

            def connect(self, host, port, keepalive):
                assert (host, port) == ("us.mqtt.bambulab.com", 8883)
                if reason == "drop":
                    raise ConnectionAbortedError("socket aborted")

            def loop(self, timeout):
                self.steps += 1
                if self.steps == 1:
                    self.on_connect(self, None, {}, Reason(reason), None)
                    if reason:
                        return 7
                    for topic, payload in messages:
                        self.on_message(self, None, Message(topic, payload))
                    return 0
                return 7

            def publish(self, topic, payload):
                broker.published.append((topic, payload))

            def subscribe(self, topic):
                broker.subscribed.append(topic)

            def disconnect(self):
                pass

        return Client()


def run(world, sessions):
    stop = threading.Event()
    broker = FakeBroker(sessions, stop)
    with Session(world) as db:
        printers = tuple(
            (p.id, p.revision, p.serial)
            for p in db.scalars(select(m.Printer).order_by(m.Printer.id))
        )
    cloudlink.account_worker(1, 1, printers, stop, factory=broker)
    return broker


def states(world):
    with Session(world) as db:
        account = db.get(m.CloudAccount, 1)
        printers = [p.status for p in db.scalars(select(m.Printer).order_by("id"))]
        return account.status, printers


def test_one_connection_per_account_reads_reports_through_shared_parser(world):
    report = json.dumps(REPORT).encode()
    broker = run(
        world,
        [
            (0, [("device/A/report", report), ("device/X/report", report)]),
            (0, []),
        ],
    )
    assert broker.users == [("u_7", "token"), ("u_7", "token")]
    assert broker.ids == ["spulenheld_test", "spulenheld_test"]
    assert broker.subscribed[:2] == ["device/A/report", "device/B/report"]
    # Only status requests, never control commands, and no repeat on reconnect.
    assert broker.published == [
        ("device/A/request", ingest.PUSH),
        ("device/B/request", ingest.PUSH),
    ]
    with Session(world) as db:
        unit = db.scalar(select(m.Ams).filter_by(printer_id=1))
        assert unit and unit.humidity == 3
        slot = db.scalar(select(m.Slot).filter_by(ams_id=unit.id))
        assert slot and slot.report["material"] == "PLA"
        assert db.scalar(select(m.Ams).filter_by(printer_id=2)) is None


def test_rejected_token_is_renewed_once_then_marked_expired(world, monkeypatch):
    renewals = []

    def renew(region, refresh):
        renewals.append(refresh)
        return cloud.Tokens("fresh", "refresh2", 4e9)

    monkeypatch.setattr(cloud, "renew", renew)
    monkeypatch.setattr(threading.Event, "wait", lambda self, t=None: self.is_set())
    broker = run(world, [(135, []), (135, []), (0, [])])
    assert renewals == ["refresh"]
    assert broker.users[1] == ("u_7", "fresh")
    assert states(world) == ("expired", ["cloud_expired", "cloud_expired"])
    assert broker.published == []


def test_lockout_while_renewing_pauses_the_account(world, monkeypatch):
    def renew(region, refresh):
        raise cloud.CloudError("blocked", 3600)

    monkeypatch.setattr(cloud, "renew", renew)
    with Session(world) as db:
        db.get(m.CloudAccount, 1).expires = 1.0
        db.commit()
    stop = threading.Event()
    waits = []

    def wait(self, timeout=None):
        waits.append(timeout)
        return True

    monkeypatch.setattr(threading.Event, "wait", wait)
    cloudlink.account_worker(
        1, 1, ((1, 1, "A"), (2, 1, "B")), stop, FakeBroker([], stop)
    )
    assert waits and waits[0] >= 3600
    with Session(world) as db:
        account = db.get(m.CloudAccount, 1)
        assert (account.status, account.message) == ("blocked", "http")
    assert states(world)[1] == ["cloud_blocked", "cloud_blocked"]


def test_real_socket_aborts_back_off_instead_of_killing_the_worker(world, monkeypatch):
    waits = []

    def wait(self, timeout=None):
        waits.append(timeout)
        return self.is_set()

    monkeypatch.setattr(threading.Event, "wait", wait)
    broker = run(world, [("drop", []), ("drop", []), (0, [])])
    assert len(broker.ids) == 3
    assert waits[:2] == [0.01, 0.02]
    assert states(world)[1] == ["offline", "offline"]


def test_worker_survives_unexpected_errors_with_backoff(world, monkeypatch):
    calls = []

    def flaky(*args):
        calls.append(args)
        if len(calls) == 1:
            raise RuntimeError("database is locked")

    monkeypatch.setattr(cloudlink, "run", flaky)
    monkeypatch.setattr(threading.Event, "wait", lambda self, t=None: False)
    cloudlink.account_worker(1, 1, (), threading.Event())
    assert len(calls) == 2


def test_overlapping_workers_renew_the_token_only_once(world, monkeypatch):
    with Session(world) as db:
        db.get(m.CloudAccount, 1).expires = 1.0
        db.commit()
    renewals, other = [], {}

    def renew(region, refresh):
        renewals.append(refresh)
        if len(renewals) == 1:
            thread = threading.Thread(
                target=lambda: other.update(r=cloudlink.credentials(1, 1, False))
            )
            thread.start()
            other["thread"] = thread
        return cloud.Tokens("fresh", "refresh2", 4e9)

    monkeypatch.setattr(cloud, "renew", renew)
    first = cloudlink.credentials(1, 1, False)
    other["thread"].join(5)
    assert renewals == ["refresh"]
    assert first[2] == other["r"][2] == "fresh"


def test_reconnect_clears_lockout_warnings_on_printers(world):
    with Session(world) as db:
        for p in db.scalars(select(m.Printer)):
            p.status = "cloud_blocked"
        db.commit()
    run(world, [(0, []), (0, [])])
    assert states(world)[1] == ["offline", "offline"]


def test_new_accounts_never_match_workers_of_deleted_ones(client, api):
    from app.db import database
    from app.main import app

    body = {"email": "me@example.com", "code": "1234"}
    assert client.post("cloud/accounts", json=body).status_code == 201
    db = next(app.dependency_overrides[database]())
    first = db.get(m.CloudAccount, 1).revision
    assert client.delete("cloud/accounts/1").status_code == 204
    cloudaccounts.attempts.clear()
    created = client.post("cloud/accounts", json=body).json()["id"]
    db.expire_all()
    assert db.get(m.CloudAccount, created).revision not in (1, first)


def test_device_list_lockout_is_persisted(client, api, monkeypatch):
    assert (
        client.post(
            "cloud/accounts", json={"email": "me@example.com", "code": "1234"}
        ).status_code
        == 201
    )
    monkeypatch.setattr(
        cloudlink, "credentials", lambda aid, rev, force: ("eu", "u_7", "t", "c")
    )
    calls = []

    def devices(region, token):
        calls.append(token)
        raise cloud.CloudError("blocked", 1800)

    monkeypatch.setattr(cloud, "devices", devices)
    reply = client.get("cloud/accounts/1/devices")
    assert reply.status_code == 429 and reply.json()["detail"] == "cloud_blocked"
    cloudaccounts.attempts.clear()
    assert client.get("cloud/accounts/1/devices").status_code == 429
    assert len(calls) == 1
    assert client.get("cloud/accounts").json()[0]["status"] == "blocked"


def test_supervisor_waits_for_a_replaced_cloud_worker(monkeypatch):
    import contextlib

    from app import transport

    started, release, stop = [], threading.Event(), threading.Event()

    def old_worker(flag):
        started.append("old")
        flag.wait()
        release.wait(10)  # still disconnecting from the broker

    def new_worker(flag):
        started.append("new")
        flag.wait()

    plans = [
        {("cloud", 1, 1, ()): (old_worker, ())},
        {("cloud", 1, 1, ((1, 1, "A"),)): (new_worker, ())},
    ]
    rounds = []

    def wanted(db):
        rounds.append(1)
        return plans[min(len(rounds) - 1, 1)]

    monkeypatch.setattr(transport, "wanted", wanted)
    monkeypatch.setattr(transport, "Session", lambda e: contextlib.nullcontext())
    thread = threading.Thread(target=transport.supervise, args=(stop,))
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while len(rounds) < 3 and time.monotonic() < deadline:
            stop.wait(0.05)
        assert started == ["old"]
        release.set()
        while "new" not in started and time.monotonic() < deadline:
            stop.wait(0.05)
        assert started == ["old", "new"]
    finally:
        release.set()
        stop.set()
        thread.join(5)
