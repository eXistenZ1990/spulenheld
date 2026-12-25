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
    monkeypatch.setenv("NOTIFY_SECONDS", "0")
    monkeypatch.setenv("DRYING_SECONDS", "0")
    monkeypatch.setenv("CATALOG_HOURS", "0")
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


def test_invalid_ranges_name_their_field(client):
    client.post("brands", json={"name": "B"})
    product = {
        "name": "Basic",
        "brand_id": 1,
        "material": "PETG",
        "colors": ["#112233"],
    }
    for change, field in [
        ({"nozzle_min": 250, "nozzle_max": 200}, "nozzle_max"),
        ({"bed_min": 90, "bed_max": 60}, "bed_max"),
        ({"diameter": 2}, "diameter"),
    ]:
        response = client.post("products", json={**product, **change})
        assert response.status_code == 422
        assert response.json() == {"fields": [field]}
    channel = {"kind": "webhook", "name": "Hook", "target": "ftp://example.org"}
    assert client.post("channels", json=channel).json() == {"fields": ["target"]}


def test_overview(client):
    prepare_stock(client)
    info = client.get("overview").json()
    assert info["value"] == 1 and info["count"] == 1
    assert info["low"] == info["dry"] == [1]
    assert info["shopping"] == [{"id": 1, "stock": 1, "need": 1}]
    assert client.put("limits", json={"grams": 10, "days": 0}).status_code == 200
    assert client.get("overview").json()["low"] == []
    limits = client.get("overview").json()["limits"]
    assert (limits["reserve_pct"], limits["reserve_grams"]) == (10, 10)
    body = {"grams": 10, "days": 0, "reserve_pct": 20, "reserve_grams": 5}
    assert client.put("limits", json=body).status_code == 200
    # Forms that omit the reserve keep it.
    assert client.put("limits", json={"grams": 10, "days": 0}).status_code == 200
    limits = client.get("overview").json()["limits"]
    assert (limits["reserve_pct"], limits["reserve_grams"]) == (20, 5)
    for bad in ({"reserve_pct": 101}, {"reserve_pct": -1}, {"reserve_grams": 501}):
        assert client.put("limits", json=bad).status_code == 422
    for kind in ["spools", "locations"]:
        response = client.post(
            "labels", json={"kind": kind, "ids": [1], "sheet": kind == "locations"}
        )
        assert response.content.startswith(b"%PDF-")
        assert b"/FontFile2" in response.content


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
    # The replay check looks the operation up in an indexed column.
    from app import models as m

    with next(app.dependency_overrides[database]()) as db:
        ops = db.query(m.Event.operation).filter(m.Event.source == "mobile").all()
        assert ("b" * 36,) in ops
    # A queued app edit made before a booking keeps the booked weight.
    booked = dict(client.get("spools/1").json(), remaining=250)
    body = {k: booked[k] for k in payload["spool"]}
    assert client.put("spools/1", json=body).status_code == 200
    payload["operation"] = "c" * 36
    payload["spool"].update(notes="from the app", loaded_remaining=300)
    assert client.post("mobile/sync", json=payload, headers=header).status_code == 200
    assert client.get("spools/1").json()["remaining"] == 250
    second = client.post("mobile/pair").json()["code"]
    client.post("logout")
    assert client.post("mobile/exchange", json={"code": second}).status_code == 401
    assert client.post("mobile/login", json=admin).json()["username"] == "admin"


def test_restore_accepts_backups_without_newer_tables(client):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    prepare_stock(client)
    printer = {"name": "Old", "host": "p.local", "serial": "OLD1", "model": "X1C"}
    assert (
        client.post("printers", json=dict(printer, code="12345678")).status_code == 201
    )
    name = client.post("backups").json()["name"]
    raw = client.get("backups/" + name).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    obj["version"] = 1  # made before these tables existed
    for table in ("jobs", "channels", "notices", "cloud_accounts"):
        obj["tables"].pop(table)
    for row in obj["tables"]["printers"]:
        del row["connection"], row["account_id"]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    older = backups.cipher().encrypt(buf.getvalue())
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=older, headers=headers).status_code == 200
    client.post("login", json=admin)
    assert client.get("spools/1").json()["remaining"] == 50
    restored = client.get("printers").json()["printers"]
    assert [(p["serial"], p["connection"]) for p in restored] == [("OLD1", "local")]


@pytest.mark.parametrize(
    "damage",
    [
        lambda tables: tables.pop("spools"),
        lambda tables: tables.pop("products"),
        lambda tables: tables.update(spools={"id": 1}),
        lambda tables: tables.update(spools=["not a row"]),
        lambda tables: tables.update(users=[]),
        # Current backups list every table, also the newer ones.
        lambda tables: tables.pop("jobs"),
    ],
)
def test_restore_refuses_damaged_backups_and_keeps_data(client, damage):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    prepare_stock(client)
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    damage(obj["tables"])
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    broken = backups.cipher().encrypt(buf.getvalue())
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=broken, headers=headers).status_code == 422
    assert client.get("spools/1").json()["remaining"] == 50


def test_trimmed_unconnected_printers_stay_unconnected(client):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    body = {"name": "Prusa", "model": "Prusa MK4S", "connection": "none"}
    assert client.post("printers", json=body).status_code == 201
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    for row in obj["tables"]["printers"]:
        del row["connection"]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    trimmed = backups.cipher().encrypt(buf.getvalue())
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=trimmed, headers=headers).status_code == 200
    client.post("login", json=admin)
    printer = client.get("printers").json()["printers"][0]
    assert (printer["connection"], printer["serial"]) == ("none", "")


def test_new_printers_get_fresh_revisions_and_ignore_stale_reports(client, monkeypatch):
    from sqlalchemy import select

    from app import ingest
    from app import models as m
    from app.db import database
    from app.main import app

    body = {"name": "Prusa", "model": "Prusa MK4S", "connection": "none"}
    assert client.post("printers", json=body).status_code == 201
    db = next(app.dependency_overrides[database]())
    printer = db.scalar(select(m.Printer))
    assert printer.revision > 1
    monkeypatch.setattr(ingest, "engine", db.get_bind())
    with pytest.raises(ingest.Superseded):
        ingest.set_status(printer.id, printer.revision, "online")


def test_restore_keeps_values_when_rows_have_different_columns(client):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    local = {"name": "A", "host": "a.local", "serial": "A1", "model": "X1C"}
    assert client.post("printers", json=dict(local, code="12345678")).status_code == 201
    body = {"name": "B", "model": "Prusa MK4S", "connection": "none"}
    assert client.post("printers", json=body).status_code == 201
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    first = obj["tables"]["printers"][0]
    del first["connection"], first["catalog_ref"]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    mixed = backups.cipher().encrypt(buf.getvalue())
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=mixed, headers=headers).status_code == 200
    client.post("login", json=admin)
    restored = client.get("printers").json()["printers"]
    assert [p["connection"] for p in restored] == ["local", "none"]


def test_restore_fills_the_filament_reserve_of_older_backups(client):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups

    body = {"grams": 50, "reserve_pct": 30, "reserve_grams": 25}
    assert client.put("limits", json=body).status_code == 200
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    for row in obj["tables"]["limits"]:
        del row["reserve_pct"], row["reserve_grams"]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    older = backups.cipher().encrypt(buf.getvalue())
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=older, headers=headers).status_code == 200
    client.post("login", json=admin)
    limits = client.get("overview").json()["limits"]
    assert limits["grams"] == 50
    assert (limits["reserve_pct"], limits["reserve_grams"]) == (10, 10)


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_reimporting_rfid_spools_clears_taken_tag_ids(client, fmt):
    prepare_stock(client)
    tags = {"tray_uuid": "A" * 32, "tag_uid": "04AABBCC", "nfc_id": "nfc-1"}
    base = {"initial": 1000, "remaining": 800, "tare": 200, "product_id": 1}
    assert client.post("spools", json=base | tags).status_code == 201
    raw = client.get("export/" + fmt).content
    result = client.post(
        f"import/{fmt}?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=raw,
    )
    assert result.status_code == 200 and result.json()["spools"] == 2
    spools = client.get("spools").json()
    assert len(spools) == 4
    tagged = [s["id"] for s in spools if s["tag_uid"] or s["tray_uuid"] or s["nfc_id"]]
    assert tagged == [2]


def test_tag_ids_repeated_within_one_import_are_kept_once(client):
    import json

    data = {
        "brands": [{"id": 1, "name": "B"}],
        "locations": [],
        "products": [
            {
                "id": 1,
                "brand_id": 1,
                "name": "P",
                "material": "PLA",
                "colors": ["#123456"],
            }
        ],
        "spools": [
            {
                "id": n,
                "product_id": 1,
                "initial": 1000,
                "remaining": 500,
                "tare": 200,
                "tag_uid": "04AABBCC",
                "nfc_id": f"nfc-{n}",
            }
            for n in (1, 2)
        ],
    }
    result = client.post(
        "import/json?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=json.dumps(data).encode(),
    )
    assert result.status_code == 200
    spools = sorted(client.get("spools").json(), key=lambda s: s["id"])
    assert [(s["tag_uid"], s["nfc_id"]) for s in spools] == [
        ("04AABBCC", "nfc-1"),
        (None, "nfc-2"),
    ]


def test_conflicts_name_their_reason(client):
    client.post("brands", json={"name": "Same"})
    duplicate = client.post("brands", json={"name": "Same"})
    assert (duplicate.status_code, duplicate.json()["detail"]) == (
        409,
        "conflict_duplicate",
    )
    client.post(
        "products",
        json={"name": "Basic", "brand_id": 1, "material": "PLA", "colors": ["#FFFFFF"]},
    )
    used = client.delete("brands/1")
    assert (used.status_code, used.json()["detail"]) == (409, "conflict_in_use")
    client.post("locations", json={"name": "A"})
    client.post("locations", json={"name": "B", "parent_id": 1})
    cycle = client.put("locations/1", json={"name": "A", "parent_id": 2})
    assert (cycle.status_code, cycle.json()["detail"]) == (409, "conflict_cycle")


def test_a_printer_edit_from_an_older_form_is_refused(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "t" * 40)
    printer = {"name": "Werkbank", "model": "Test", "connection": "none"}
    assert client.post("printers", json=printer).status_code == 201
    opened = client.get("printers").json()["printers"][0]["revision"]
    # Someone else saves first.
    first = client.put("printers/1", json=dict(printer, name="A", revision=opened))
    assert first.status_code == 200
    # The form opened before that save must not overwrite it.
    stale = client.put("printers/1", json=dict(printer, name="B", revision=opened))
    assert stale.status_code == 409
    assert stale.json()["detail"] == "conflict_changed"
    assert client.get("printers").json()["printers"][0]["name"] == "A"
    # Without a revision (older clients) the edit still works.
    assert client.put("printers/1", json=dict(printer, name="C")).status_code == 200


def test_a_spool_edit_without_tag_fields_keeps_the_learned_tags(client):
    client.post("brands", json={"name": "ABC"})
    client.post(
        "products",
        json={"brand_id": 1, "name": "Basic", "colors": ["#001122"], "material": "PLA"},
    )
    spool = {"product_id": 1, "remaining": 1000, "tare": 200, "initial": 1000}
    tags = {"tray_uuid": "A" * 32, "tag_uid": "04AABBCC", "nfc_id": "nfc-1"}
    assert client.post("spools", json=dict(spool, **tags)).status_code == 201
    # A form opened before a printer learned the tags leaves them out.
    edited = client.put("spools/1", json=dict(spool, notes="Regal oben"))
    assert edited.status_code == 200
    assert {k: edited.json()[k] for k in tags} == tags
    # Sending them explicitly still clears them.
    cleared = client.put("spools/1", json=dict(spool, tray_uuid=None))
    assert cleared.json()["tray_uuid"] is None
    assert cleared.json()["tag_uid"] == "04AABBCC"


def test_minimum_stock(client):
    prepare_stock(client)
    path = "shopping/1/minimum"

    def shopping():
        return client.get("overview").json()["shopping"]

    assert client.put(path, json={"quantity": 1}).status_code == 204
    assert shopping() == []
    assert (
        client.put(
            "spools/1",
            json={"product_id": 1, "initial": 1000, "remaining": 0, "tare": 200},
        ).status_code
        == 200
    )
    assert shopping() == [{"id": 1, "stock": 0, "need": 1}]
    assert client.post(
        "spools",
        json={"product_id": 1, "initial": 1000, "remaining": 1000, "tare": 200},
    ).is_success
    assert shopping() == []
    client.put("shopping/1", json={"quantity": 2})
    assert client.put(path, json={"quantity": 3}).status_code == 204
    assert shopping() == [{"id": 1, "stock": 1, "need": 4, "manual": 2, "minimum": 3}]
    assert client.put(path, json={"quantity": 0}).status_code == 204
    assert shopping() == [{"id": 1, "stock": 1, "need": 2, "manual": 2, "minimum": 0}]
    assert client.put(path, json={"quantity": -1}).status_code == 422


def test_manual_shopping(client):
    prepare_stock(client)
    path = "shopping/1"

    def shopping():
        return client.get("overview").json()["shopping"]

    assert client.put(path, json={"quantity": 2}).status_code == 204
    assert shopping() == [{"id": 1, "stock": 1, "need": 3, "manual": 2, "minimum": 2}]
    product = {
        "name": "Basic",
        "brand_id": 1,
        "material": "PLA",
        "minimum": 0,
        "colors": ["#ffffff"],
    }
    assert client.put("products/1", json=product).status_code == 200
    assert shopping() == [{"id": 1, "stock": 1, "need": 2, "manual": 2, "minimum": 0}]
    for invalid in (-1, 1.5, 100001):
        assert client.put(path, json={"quantity": invalid}).status_code == 422
    assert client.put("shopping/999", json={"quantity": 1}).status_code == 404
    assert client.put(path, json={"quantity": 0}).status_code == 204
    assert shopping() == []
    reader = dict(admin, username="viewer")
    client.post("users", json=dict(reader, role="reader"))
    client.post("login", json=reader)
    assert client.put(path, json={"quantity": 1}).status_code == 403


def test_shopping_only_variant(client, monkeypatch):
    from app import offers

    url = "https://eu.store.bambulab.com/de/products/pla-basic-filament?id=12345"
    monkeypatch.setattr(
        offers, "live", lambda cache: {"12345": {"name": "Basic", "url": url}}
    )
    path = "shopping/bambu/12345"
    assert client.put("shopping/bambu/99999", json={"quantity": 1}).status_code == 404
    for qty in [1, 3]:
        assert client.put(path, json={"quantity": qty}).status_code == 204
        items = client.get("overview").json()["shopping"]
        assert (
            len(items) == 1 and items[0]["sku"] == "12345" and items[0]["need"] == qty
        )
    assert not client.get("products").json()
    monkeypatch.setattr(offers, "live", lambda cache: {})
    assert client.get("overview").json()["shopping"][0]["name"] == "Basic"
    assert client.put(path, json={"quantity": 0}).status_code == 204
    assert not client.get("overview").json()["shopping"]
    reader = dict(admin, username="viewer")
    client.post("users", json=dict(reader, role="reader"))
    client.post("login", json=reader)
    assert client.put(path, json={"quantity": 1}).status_code == 403


def test_variant_watch_without_inventory(client, monkeypatch):
    from app import offers

    monkeypatch.setattr(offers, "live", lambda cache: {"12345": {"name": "Green"}})
    path = "offers/12345/watch"
    assert client.put(path, json={"target": 0}).status_code == 422
    assert client.put("offers/99999/watch", json={"target": 1000}).status_code == 404
    assert client.put(path, json={"target": 1500, "restock": True}).status_code == 204
    assert client.get("offers").json()["watches"]["12345"]["target"] == 1500
    assert not client.get("products").json()
    assert not client.get("overview").json()["shopping"]
    assert client.put(path, json={"restock": True}).status_code == 204
    assert client.get("offers").json()["watches"]["12345"]["target"] is None
    reader = dict(admin, username="viewer")
    client.post("users", json=dict(reader, role="reader"))
    client.post("login", json=reader)
    assert client.put(path, json={}).status_code == 403
    client.post("login", json=admin)
    monkeypatch.setattr(offers, "live", lambda cache: {})
    assert client.put(path, json={}).status_code == 204
    assert not client.get("offers").json()["watches"]


def test_the_spool_list_needs_a_fixed_number_of_queries(client):
    def queries():
        seen = []
        sessions = app.dependency_overrides[database]()
        bind = next(sessions).get_bind()
        sessions.close()

        def count(conn, cursor, statement, *args):
            seen.append(statement)

        event.listen(bind, "before_cursor_execute", count)
        assert client.get("spools").status_code == 200
        event.remove(bind, "before_cursor_execute", count)
        return len(seen)

    prepare_stock(client)
    few = queries()
    spool = {"product_id": 1, "initial": 1000, "remaining": 500, "tare": 200}
    for _ in range(10):
        assert client.post("spools", json=spool).status_code == 201
    assert queries() == few
