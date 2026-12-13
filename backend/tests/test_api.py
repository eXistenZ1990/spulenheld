import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app

admin = {"username": "admin", "password": "testing-only-123"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PRINTER_WORKERS", "0")
    monkeypatch.setenv("BACKUP_HOURS", "0")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "b" * 40)
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")

    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    def override():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[database] = override
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        assert c.get("session").json()["setup"]
        assert c.post("setup", json=admin).status_code == 200
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


def test_roles(client):
    assert client.post("setup", json=admin).status_code == 409
    reader = dict(admin, username="guest")
    assert client.post("users", json=dict(reader, role="reader")).status_code == 201
    token = client.post("tokens").json()["token"]
    client.post("logout")
    assert client.get("brands").status_code == 401
    assert (
        client.get("brands", headers={"Authorization": "Bearer " + token}).status_code
        == 200
    )
    assert client.post("login", json=reader).status_code == 200
    assert client.get("brands").status_code == 200
    assert client.post("brands", json={"name": "Test"}).status_code == 403
    assert client.post("users", json=dict(reader, role="admin")).status_code == 403


def test_inventory(client):
    brand = client.post("brands", json={"name": "ABC"}).json()
    assert client.post("brands", json={"name": "ABC"}).status_code == 409
    product = {
        "brand_id": brand["id"],
        "name": "Basic",
        "colors": ["#001122"],
        "material": "PLA",
    }
    assert client.post("products", json=dict(product, diameter=3)).status_code == 422
    assert client.post("products", json=product).status_code == 201
    assert client.delete("brands/1").status_code == 409
    spool = {"product_id": 1, "remaining": 1000, "tare": 200, "initial": 1000}
    assert client.post("spools", json=dict(spool, remaining=-1)).status_code == 422
    row = client.post("spools", json=spool).json()
    assert row["meters"] == pytest.approx(335.3, abs=0.1)
    assert client.post("locations", json={"name": "Rack"}).status_code == 201
    assert (
        client.put("spools/1", json=dict(spool, location_id=1, remaining=500)).json()[
            "percent"
        ]
        == 50
    )
    assert client.get("spools/1").json()["location_id"] == 1
    assert {e["kind"] for e in client.get("spools/1/events").json()} == {
        "created",
        "moved",
        "weighed",
    }
    for k in ["spools", "products", "brands", "locations"]:
        assert client.delete(k + "/1").status_code == 204
        assert client.get(k + "/1").status_code == 404


def test_hierarchy(client):
    client.post("locations", json={"name": "A"})
    client.post("locations", json={"name": "B", "parent_id": 1})
    assert (
        client.put("locations/1", json={"name": "A", "parent_id": 2}).status_code == 409
    )
    assert client.delete("locations/1").status_code == 409
    assert client.get("locations/1").json()["parent_id"] is None


def test_printer_permissions(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "t" * 40)
    printer = {
        "name": "Test",
        "host": "printer.local",
        "serial": "ABC",
        "model": "X1C",
        "code": "private-code",
    }
    assert client.post("printers", json=printer).status_code == 201
    result = client.get("printers")
    assert "private-code" not in result.text and "encrypted_code" not in result.text
    assert (
        client.put("printers/1", json=dict(printer, code="", host="other")).status_code
        == 422
    )
    assert (
        client.put(
            "printers/1", json=dict(printer, code="", name="Changed")
        ).status_code
        == 200
    )
    user = dict(admin, username="viewer")
    client.post("users", json=dict(user, role="reader"))
    client.post("login", json=user)
    assert client.delete("printers/1").status_code == 403
    assert client.post("slots/1/assign", json={"spool_id": 1}).status_code == 403
    assert client.get("discovery").status_code == 403
    client.post("login", json=admin)
    assert client.delete("printers/1").status_code == 204


def prepare_stock(client):
    client.post("brands", json={"name": "Test", "tare": 200})
    client.post(
        "products",
        json={
            "name": "Basic",
            "brand_id": 1,
            "material": "PLA",
            "price": 20,
            "colors": ["#abcd12", "#23ffab"],
            "minimum": 2,
            "shop": "https://example.test/",
        },
    )
    client.post("locations", json={"name": "Box"})
    client.post(
        "spools",
        json={
            "initial": 1000,
            "remaining": 50,
            "tare": 200,
            "product_id": 1,
            "location_id": 1,
            "opened": "2020-01-01",
            "notes": "=SUM(1,2)",
        },
    )


def test_overview(client):
    prepare_stock(client)
    info = client.get("overview").json()
    assert info["value"] == 1 and info["count"] == 1
    assert info["low"] == info["dry"] == [1]
    assert info["shopping"] == [{"id": 1, "stock": 1, "need": 1}]
    assert client.put("limits", json={"grams": 10, "days": 0}).status_code == 200
    assert client.get("overview").json()["low"] == []
    for kind in ["spools", "locations"]:
        response = client.post(
            "labels", json={"kind": kind, "ids": [1], "sheet": kind == "locations"}
        )
        assert response.content.startswith(b"%PDF-")


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_transfer(client, fmt):
    prepare_stock(client)
    raw = client.get("export/" + fmt).content
    if fmt == "csv":
        assert b"'=SUM" in raw
    for preview in ["true", "false"]:
        result = client.post(
            "import/" + fmt + "?preview=" + preview,
            headers={"Content-Type": "application/octet-stream"},
            content=raw,
        )
        assert result.status_code == 200 and result.json()["spools"] == 1
        assert len(client.get("spools").json()) == (1 if preview == "true" else 2)
    assert client.get("spools/2").json()["notes"] == "=SUM(1,2)"


def test_spoolman(client):
    raw = b'[{"id":44,"location":"Box","used_weight":300,"filament":{"id":54,"name":"X","vendor":{"name":"Y"},"weight":750,"material":"PLA","color_hex":"AABBCC"}}]'
    result = client.post(
        "import/spoolman?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=raw,
    )
    assert result.status_code == 200
    assert client.get("spools/1").json()["remaining"] == 450
    assert client.get("products/1").json()["colors"] == ["#AABBCC"]


def test_restore(client, tmp_path):
    prepare_stock(client)
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "item").write_bytes(b"old")
    name = client.post("backups").json()["name"]
    data = client.get("backups/" + name).content
    assert b"Basic" not in data
    (uploads / "item").write_bytes(b"new")
    client.delete("spools/1")
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=data[:-7], headers=headers).status_code == 422
    assert client.get("spools").json() == []
    assert client.post("restore", content=data, headers=headers).status_code == 200
    assert client.get("spools").status_code == 401
    client.post("login", json=admin)
    assert client.get("spools/1").json()["remaining"] == 50
    assert (uploads / "item").read_bytes() == b"old"
    assert len(client.get("backups").json()["files"]) == 2


def test_readers_cannot_manage_backups_or_import(client):
    user = dict(admin, username="readonly")
    client.post("users", json=dict(user, role="reader"))
    client.post("login", json=user)
    assert client.get("backups").status_code == 403
    assert client.post("backups").status_code == 403
    assert client.put("limits", json={"grams": 80}).status_code == 403
    for url in ["restore", "import/json?preview=false"]:
        assert (
            client.post(
                url, content=b"{}", headers={"Content-Type": "application/octet-stream"}
            ).status_code
            == 403
        )
    assert client.get("overview").status_code == 200


def test_invalid_import_rolls_back_earlier_rows(client):
    raw = b'{"brands":[{"id":1,"name":"Test"}],"products":[],"locations":[{"id":1,"name":"Self","parent_id":1}],"spools":[]}'
    result = client.post(
        "import/json?preview=false",
        content=raw,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert result.status_code == 422
    assert client.get("brands").json() == []
    assert client.get("locations").json() == []


def test_mobile_pairing_and_retry(client):
    code = client.post("mobile/pair").json()["code"]
    auth = client.post("mobile/exchange", json={"code": code}).json()
    assert auth["role"] == "admin"
    assert client.post("mobile/exchange", json={"code": code}).status_code == 401
    header = {"Authorization": "Bearer " + auth["token"]}
    assert client.post("mobile/pair", headers=header).status_code == 403
    client.post("brands", json={"name": "Test"})
    client.post(
        "products",
        json={"name": "Basic", "brand_id": 1, "material": "PLA", "colors": ["#AABBCC"]},
    )
    payload = {
        "operation": "a" * 36,
        "spool": {"initial": 1000, "tare": 100, "remaining": 400, "product_id": 1},
    }
    for _ in range(2):
        assert client.post("mobile/sync", json=payload, headers=header).json() == {
            "id": 1
        }
    assert len(client.get("spools").json()) == 1
    payload["operation"] = "b" * 36
    payload["spool_id"] = 1
    payload["spool"]["remaining"] = 300
    assert client.post("mobile/sync", json=payload, headers=header).status_code == 200
    assert client.get("spools/1").json()["remaining"] == 300
    events = client.get("spools/1/events").json()
    assert len(events) == 2 and events[0]["source"] == "mobile"
    second = client.post("mobile/pair").json()["code"]
    client.post("logout")
    assert client.post("mobile/exchange", json={"code": second}).status_code == 401
    assert client.post("mobile/login", json=admin).json()["username"] == "admin"
