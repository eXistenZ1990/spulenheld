import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app import auth
from app import models as m
from app.db import Base, database
from app.main import app

admin = {"username": "admin", "password": "testing-only-123"}
anna = {"username": "anna", "password": "anna-password-1", "role": "user"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for key in ("PRINTER_WORKERS", "BACKUP_HOURS", "NOTIFY_SECONDS"):
        monkeypatch.setenv(key, "0")
    monkeypatch.setenv("DRYING_SECONDS", "0")
    monkeypatch.setenv("CATALOG_HOURS", "0")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "u" * 40)
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")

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
        yield c, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_admins_list_change_and_remove_users(env):
    c, engine = env
    assert c.post("users", json=anna).status_code == 201
    users = c.get("users").json()
    assert [(u["username"], u["role"]) for u in users] == [
        ("admin", "admin"),
        ("anna", "user"),
    ]
    aid = users[1]["id"]
    assert c.put(f"users/{aid}", json={"role": "reader"}).json()["role"] == "reader"
    # A new password signs the user out everywhere.
    other = TestClient(app, base_url="http://testserver/api/v1/")
    assert (
        other.post(
            "login", json={"username": "anna", "password": anna["password"]}
        ).status_code
        == 200
    )
    assert (
        c.put(f"users/{aid}", json={"password": "a-new-password-2"}).status_code == 200
    )
    assert other.get("session").json()["user"] is None
    assert (
        other.post(
            "login", json={"username": "anna", "password": "a-new-password-2"}
        ).status_code
        == 200
    )
    # Readers cannot manage users.
    assert other.get("users").status_code == 403
    with Session(engine) as db:
        db.add(m.Event(spool_id=1, user_id=aid, kind="x", source="manual", data={}))
        db.commit()
    assert c.delete(f"users/{aid}").status_code == 204
    assert [u["username"] for u in c.get("users").json()] == ["admin"]
    with Session(engine) as db:
        assert db.scalars(select(m.Event)).one().user_id is None


def test_the_last_admin_and_oneself_stay(env):
    c, _ = env
    me = c.get("users").json()[0]["id"]
    assert c.put(f"users/{me}", json={"role": "user"}).status_code == 409
    assert c.delete(f"users/{me}").status_code == 409
    assert c.put("users/99", json={"role": "user"}).status_code == 404


def test_users_change_their_own_password(env):
    c, _ = env
    body = {"current": "wrong-password-0", "password": "brand-new-pass-1"}
    assert c.post("account/password", json=body).status_code == 401
    body["current"] = admin["password"]
    assert c.post("account/password", json=body).status_code == 200
    # This session stays signed in; the old password no longer works.
    assert c.get("session").json()["user"]["username"] == "admin"
    assert c.post("login", json=admin).status_code == 401


def test_sessions_are_extended_while_used(env, monkeypatch):
    c, engine = env
    with Session(engine) as db:
        cred = db.scalars(select(m.Credential)).one()
        cred.expires = time.time() + 60  # almost expired
        db.commit()
    answer = c.get("users")
    assert answer.status_code == 200
    assert "session=" in answer.headers.get("set-cookie", "")
    with Session(engine) as db:
        left = db.scalars(select(m.Credential)).one().expires - time.time()
    assert left > auth.SESSION_SECONDS - 60


def test_an_admin_setting_their_own_password_stays_signed_in(env):
    c, _ = env
    me = c.get("users").json()[0]["id"]
    assert c.put(f"users/{me}", json={"password": "another-pass-12"}).status_code == 200
    assert c.get("session").json()["user"]["username"] == "admin"


def test_repeated_wrong_passwords_are_throttled(env, monkeypatch):
    c, _ = env
    monkeypatch.setattr(auth, "failures", auth.Failures())
    wrong = {"username": "admin", "password": "not-the-password"}
    for _ in range(auth.FAILURES_PER_NAME):
        assert c.post("login", json=wrong).status_code == 401
    # Even the right password waits now, so guessing gains nothing.
    blocked = c.post("login", json=admin)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    assert c.post("mobile/login", json=admin).status_code == 429
    # Other accounts are not affected by the name's lockout.
    other = {"username": "someone", "password": "whatever-123"}
    assert c.post("login", json=other).status_code == 401


def test_unknown_names_cost_a_password_check(env, monkeypatch):
    c, _ = env
    checked = []

    class Spy:
        def verify(self, stored, password):
            checked.append(stored)
            return False

        def hash(self, password):
            return auth.hasher.hash(password)

    monkeypatch.setattr(auth, "hasher", Spy())
    body = {"username": "ghost", "password": "x" * 12}
    assert c.post("login", json=body).status_code == 401
    assert checked == [auth.DUMMY_HASH]


def test_an_app_signs_out_only_its_own_token(env):
    c, _ = env
    first = c.post("mobile/login", json=admin).json()["token"]
    second = c.post("mobile/login", json=admin).json()["token"]
    bearer = TestClient(app, base_url="http://testserver/api/v1/")
    header = {"Authorization": "Bearer " + first}
    assert bearer.delete("tokens/current", headers=header).status_code == 204
    assert bearer.get("spools", headers=header).status_code == 401
    assert (
        bearer.get("spools", headers={"Authorization": "Bearer " + second}).status_code
        == 200
    )
    # A web session is not an app token and stays.
    assert c.delete("tokens/current").status_code == 409
    assert c.get("session").json()["user"]["username"] == "admin"


def test_parallel_guesses_cannot_pass_the_limit_together(monkeypatch):
    f = auth.Failures()
    keys = [("name:x", 3)]
    # Each attempt takes its slot before the password check runs.
    assert [f.reserve(keys, 0.0) for _ in range(5)] == [0, 0, 0, 900.0, 900.0]


def test_guessing_the_current_password_is_throttled(env):
    c, _ = env
    body = {"current": "wrong-password-0", "password": "brand-new-pass-1"}
    for _ in range(auth.FAILURES_PER_NAME):
        assert c.post("account/password", json=body).status_code == 401
    body["current"] = admin["password"]
    assert c.post("account/password", json=body).status_code == 429


def test_live_clients_share_one_snapshot_per_version(env, monkeypatch):
    from app import printers, reports

    c, engine = env
    monkeypatch.setattr(printers, "engine", engine)
    monkeypatch.setattr(printers, "_shared", {})
    built = []
    original = printers.snapshot
    monkeypatch.setattr(
        printers,
        "snapshot",
        lambda db, admin=False: built.append(admin) or original(db, admin),
    )
    reports.changed()
    token = c.post("mobile/login", json=admin).json()["token"]
    header = {"Authorization": "Bearer " + token}
    first = []
    for _ in range(2):
        with c.websocket_connect("/api/v1/live", headers=header) as ws:
            first.append(ws.receive_json())
    assert first[0] == first[1] and first[0]["stock"] == reports.stock
    assert built == [True]
