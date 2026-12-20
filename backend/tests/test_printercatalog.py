import json
import time
import urllib.error
from email.message import Message

import pytest

from app import backups
from app import catalogsync as cs
from app import printersync as ps
from app.db import database
from app.main import app
from tests.test_api import admin
from tests.test_catalog import login_as

REPO = "acme/profiles@main"
PNG = ps.PNG + b"picture"


def missing(url):
    return urllib.error.HTTPError(url, 404, "Not Found", Message(), None)


def raw(path):
    return ps.raw_url(REPO, path)


def vendor(label, *names):
    models = [{"name": n, "sub_path": f"machine/{n}.json"} for n in names]
    return {"name": label, "machine_model_list": models}


@pytest.fixture
def library(monkeypatch):
    files: dict = {
        ps.listing_url(REPO): [
            {"name": "BBL.json", "type": "file"},
            {"name": "BBL", "type": "dir"},
            {"name": "Prusa.json", "type": "file"},
            {"name": "Broken.json", "type": "file"},
            {"name": "Custom.json", "type": "file"},
            {"name": "check.py", "type": "file"},
        ],
        raw("BBL.json"): vendor(
            "Bambulab", "Bambu Lab P1S", "Bambu Lab X1 Carbon", "Bambu Lab A1 mini"
        ),
        raw("BBL/machine/Bambu Lab P1S.json"): {"model_id": "C12"},
        raw("BBL/machine/Bambu Lab X1 Carbon.json"): {"model_id": "BL-P001"},
        raw("Prusa.json"): {
            "name": "Prusa",
            "machine_model_list": [
                {"name": "Prusa MK4S"},
                {"name": "Prusa CORE One"},
                {"name": ""},
                "not an object",
            ],
        },
        raw("Broken.json"): ValueError("broken index"),
        raw("Custom.json"): vendor("Custom", "My Klipper"),
        raw("BBL/Bambu Lab P1S_cover.png"): PNG,
        raw("Prusa/Prusa MK4S_cover.png"): b"<html>not a picture</html>",
    }
    calls: list[str] = []

    def fake(url, limit=None):
        calls.append(url)
        answer = files.get(url, missing(url))
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()

    monkeypatch.setenv("PRINTER_CATALOG_REPO", REPO)
    monkeypatch.setenv("PRINTER_CATALOG_BAMBU_REPO", "")
    monkeypatch.setattr(cs, "fetch_bytes", fake)
    return files, calls


STUDIO = "bambu/studio@master"


def studio_raw(path):
    return ps.raw_url(STUDIO, path)


@pytest.fixture
def studio(library, monkeypatch):
    """Bambu Studio lists the P1S too and a P3C the main library lacks."""
    files, calls = library
    files[studio_raw("BBL.json")] = vendor("Bambulab", "Bambu Lab P1S", "Bambu Lab P3C")
    files[studio_raw("BBL/machine/Bambu Lab P1S.json")] = {"model_id": "WRONG"}
    files[studio_raw("BBL/machine/Bambu Lab P3C.json")] = {"model_id": "N11"}
    files[studio_raw("BBL/Bambu Lab P3C_cover.png")] = PNG
    monkeypatch.setenv("PRINTER_CATALOG_BAMBU_REPO", STUDIO)
    return files, calls


def models(client):
    return {e["full_name"]: e for e in client.get("printer-catalog").json()["models"]}


def test_series_and_manufacturer_names():
    assert ps.series_of("P1S") == "P"
    assert ps.series_of("X1 Carbon") == "X"
    assert ps.series_of("Ender-3 V3 KE") == "Ender"
    assert ps.series_of("MK3.5") == "MK"
    assert ps.series_of("CORE One") == "CORE"
    names = ["Bambu Lab A1", "Bambu Lab H2D Pro"]
    assert ps.manufacturer("BBL", "Bambulab", names) == "Bambu Lab"
    # A lone model keeps at least one word of its own.
    assert ps.manufacturer("Sovol", "Sovol", ["Sovol Zero"]) == "Sovol"
    assert ps.manufacturer("Odd", "Odd Co", ["Other Brand X"]) == "Odd Co"


def test_repo_setting(monkeypatch):
    monkeypatch.delenv("PRINTER_CATALOG_REPO", raising=False)
    assert ps.repo() == ps.DEFAULT_REPO
    monkeypatch.setenv("PRINTER_CATALOG_REPO", "")
    assert ps.repo() == ""
    monkeypatch.setenv("PRINTER_CATALOG_REPO", "../evil")
    assert ps.repo() == ""
    assert ps.raw_url(REPO, "BBL/A b.png").endswith("/profiles/BBL/A%20b.png")
    monkeypatch.delenv("PRINTER_CATALOG_BAMBU_REPO", raising=False)
    assert ps.bambu_repo() == ps.DEFAULT_BAMBU_REPO
    monkeypatch.setenv("PRINTER_CATALOG_BAMBU_REPO", "")
    assert ps.bambu_repo() == ""
    monkeypatch.setenv("PRINTER_CATALOG_BAMBU_REPO", "a/../b")
    assert ps.bambu_repo() == ""


def test_bambu_studio_adds_models_the_library_lacks(client, studio):
    files, calls = studio
    result = client.post("printer-catalog/sync").json()
    found = {e["full_name"]: e for e in result["models"]}
    p3c = found["Bambu Lab P3C"]
    assert (p3c["manufacturer"], p3c["series"], p3c["name"]) == (
        "Bambu Lab",
        "P",
        "P3C",
    )
    assert (p3c["model_id"], p3c["protocol"], p3c["ref"]) == (
        "N11",
        "bambu",
        "BBL/Bambu Lab P3C",
    )
    # Models the main library has keep its data; their files are not loaded.
    assert found["Bambu Lab P1S"]["model_id"] == "C12"
    assert studio_raw("BBL/machine/Bambu Lab P1S.json") not in calls
    names = [s["name"] for s in result["sources"]]
    assert names == ["acme/profiles", "bambu/studio"]
    assert result["sources"][1]["status"] == "ok"
    assert [s["count"] for s in result["sources"]] == [5, 1]
    # Its picture comes from Bambu Studio when the main library has none.
    image = client.get(f"printer-catalog/{p3c['id']}/image")
    assert image.content == PNG
    # Once the main library lists the model, the row and its link stay.
    files[raw("BBL.json")] = vendor("Bambulab", "Bambu Lab P1S", "Bambu Lab P3C")
    files[raw("BBL/machine/Bambu Lab P3C.json")] = {"model_id": "N11"}
    after = models_after_sync(client)
    assert after["Bambu Lab P3C"]["id"] == p3c["id"]
    assert [s["status"] for s in client.get("printer-catalog").json()["sources"]] == [
        "error",  # Broken.json
        "ok",
    ]


def test_failing_bambu_studio_keeps_its_models(client, studio):
    files, _ = studio
    p3c = models_after_sync(client)["Bambu Lab P3C"]
    files[studio_raw("BBL.json")] = ValueError("rate limited")
    files[raw("BBL.json")] = vendor("Bambulab", "Bambu Lab P1S", "Bambu Lab P2S")
    result = client.post("printer-catalog/sync").json()
    found = {e["full_name"]: e for e in result["models"]}
    assert found["Bambu Lab P3C"]["id"] == p3c["id"]
    # New models still arrive; dropped ones wait for both sources.
    assert "Bambu Lab P2S" in found and "Bambu Lab X1 Carbon" in found
    source = result["sources"][1]
    assert source["status"] == "error" and source["message"] == "rate limited"
    # The kept P3C still counts for Bambu Studio, not the main library.
    assert [s["count"] for s in result["sources"]] == [len(found) - 1, 1]


def test_pictures_fall_back_to_bambu_studio_for_bambu_only(studio):
    _, calls = studio
    assert ps.cover(REPO, "BBL", "Bambu Lab P3C") == PNG
    assert ps.cover(REPO, "BBL", "Bambu Lab H3C") is None  # neither has one
    calls.clear()
    assert ps.cover(REPO, "Prusa", "Prusa CORE One") is None
    assert not [c for c in calls if c.startswith(studio_raw(""))]


def test_bambu_studio_waits_for_a_failed_bambu_index(client, studio):
    files, calls = studio
    models_after_sync(client)
    files[raw("BBL.json")] = ValueError("down")
    calls.clear()
    found = models_after_sync(client)
    assert {"Bambu Lab P1S", "Bambu Lab P3C"} <= set(found)
    assert not [c for c in calls if c.startswith(studio_raw(""))]


def test_disabled_bambu_studio_drops_its_source(client, studio, monkeypatch):
    _, calls = studio
    models_after_sync(client)
    monkeypatch.setenv("PRINTER_CATALOG_BAMBU_REPO", "")
    calls.clear()
    result = client.post("printer-catalog/sync").json()
    assert "Bambu Lab P3C" not in {e["full_name"] for e in result["models"]}
    assert [s["name"] for s in result["sources"]] == ["acme/profiles"]
    assert not [c for c in calls if c.startswith(studio_raw(""))]


def test_sync_lists_manufacturers_series_and_models(client, library):
    result = client.post("printer-catalog/sync").json()
    found = {e["full_name"]: e for e in result["models"]}
    assert set(found) == {
        "Bambu Lab A1 mini",
        "Bambu Lab P1S",
        "Bambu Lab X1 Carbon",
        "Prusa CORE One",
        "Prusa MK4S",
    }
    p1s = found["Bambu Lab P1S"]
    assert (p1s["manufacturer"], p1s["series"], p1s["name"]) == (
        "Bambu Lab",
        "P",
        "P1S",
    )
    assert (p1s["model_id"], p1s["connectable"], p1s["picture"]) == ("C12", True, True)
    assert p1s["protocol"] == "bambu"
    assert found["Bambu Lab A1 mini"]["model_id"] is None  # model file missing
    assert found["Prusa MK4S"]["series"] == "MK"
    # Prusa printers connect over PrusaLink; their models carry no device code.
    assert found["Prusa MK4S"]["connectable"]
    assert found["Prusa MK4S"]["protocol"] == "prusalink"
    assert found["Prusa MK4S"]["model_id"] is None
    source = result["sources"][0]
    assert source["name"] == "acme/profiles"
    assert source["status"] == "error" and "Broken" in source["message"]


def test_pictures_are_cached_or_marked_missing(client, library):
    files, calls = library
    client.post("printer-catalog/sync")
    found = models(client)
    url = f"printer-catalog/{found['Bambu Lab P1S']['id']}/image"
    first = client.get(url)
    assert first.content == PNG and first.headers["content-type"] == "image/png"
    assert "max-age" in first.headers["cache-control"]
    calls.clear()
    assert client.get(url).content == PNG and not calls
    gone = f"printer-catalog/{found['Bambu Lab X1 Carbon']['id']}/image"
    assert client.get(gone).status_code == 404
    assert not models(client)["Bambu Lab X1 Carbon"]["picture"]
    calls.clear()
    assert client.get(gone).status_code == 404 and not calls
    # A later refresh retries pictures that were missing.
    files[raw("BBL/Bambu Lab X1 Carbon_cover.png")] = PNG
    client.post("printer-catalog/sync")
    assert client.get(gone).content == PNG
    # Something other than a PNG is refused and not stored.
    bad = f"printer-catalog/{found['Prusa MK4S']['id']}/image"
    assert client.get(bad).status_code == 503
    assert models(client)["Prusa MK4S"]["picture"]


def test_failed_vendors_keep_their_models(client, library):
    files, _ = library
    files[raw("Broken.json")] = vendor("Broken", "Broken One")
    client.post("printer-catalog/sync")
    before = models(client)
    assert before["Broken One"]["manufacturer"] == "Broken"
    files[raw("Broken.json")] = ValueError("down")
    client.post("printer-catalog/sync")
    after = models(client)
    assert after["Broken One"]["id"] == before["Broken One"]["id"]
    assert after["Bambu Lab P1S"]["id"] == before["Bambu Lab P1S"]["id"]


def test_listing_failure_and_shrink_keep_the_mirror(client, library):
    files, _ = library
    client.post("printer-catalog/sync")
    listing = ps.listing_url(REPO)
    files[listing] = ValueError("rate limited")
    result = client.post("printer-catalog/sync").json()
    assert len(result["models"]) == 5
    assert result["sources"][0]["message"] == "rate limited"
    files[listing] = [{"name": "Prusa.json", "type": "file"}]
    result = client.post("printer-catalog/sync").json()
    assert len(result["models"]) == 5 and "shrank" in result["sources"][0]["message"]
    result = client.post("printer-catalog/sync?force=true").json()
    assert len(result["models"]) == 2 and result["sources"][0]["status"] == "ok"


def test_roles_and_disabled_catalog(client, library, monkeypatch):
    client.post("printer-catalog/sync")
    login_as(client, "user")
    assert client.post("printer-catalog/sync").status_code == 403
    assert "message" not in client.get("printer-catalog").json()["sources"][0]
    client.post("logout")
    client.post("login", json=admin)
    monkeypatch.setenv("PRINTER_CATALOG_REPO", "")
    listing = client.get("printer-catalog").json()
    assert not listing["enabled"] and len(listing["models"]) == 5
    assert client.post("printer-catalog/sync").status_code == 409


def test_printers_without_connection(client, library):
    client.post("printer-catalog/sync")
    found = models(client)
    prusa = {
        "name": "Werkstatt",
        "model": "Prusa MK4S",
        "catalog_ref": found["Prusa MK4S"]["ref"],
        "connection": "none",
    }
    assert client.post("printers", json=prusa).status_code == 201
    assert client.post("printers", json=dict(prusa, name="Zweiter")).status_code == 201
    # Prusa printers cannot use the Bambu protocol.
    local = dict(prusa, connection="local", host="p.local", serial="S1", code="1234")
    assert (
        client.post("printers", json=local).json()["detail"]
        == "catalog_not_connectable"
    )
    printers = client.get("printers").json()["printers"]
    assert [p["serial"] for p in printers] == ["", ""]
    assert printers[0]["catalog_id"] == found["Prusa MK4S"]["id"]
    assert printers[0]["status"] == "offline" and printers[0]["host"] == ""
    renamed = dict(prusa, name="Umbenannt")
    assert client.put("printers/1", json=renamed).status_code == 200
    assert client.get("printers").json()["printers"][0]["name"] == "Umbenannt"


def test_unconnected_bambu_can_connect_later_but_not_back(client, library):
    client.post("printer-catalog/sync")
    p1s = models(client)["Bambu Lab P1S"]
    base = {"name": "P1S", "model": p1s["full_name"], "catalog_ref": p1s["ref"]}
    assert (
        client.post("printers", json=dict(base, connection="none")).status_code == 201
    )
    local = dict(base, connection="local", host="p.local", serial="01P", code="1234")
    assert client.put("printers/1", json=dict(local, code="")).status_code == 422
    assert client.put("printers/1", json=local).status_code == 200
    printer = client.get("printers").json()["printers"][0]
    assert (printer["serial"], printer["connection"]) == ("01P", "local")
    assert (
        client.put("printers/1", json=dict(base, connection="none")).status_code == 409
    )
    assert client.post("printers", json=dict(local, serial="")).status_code == 422


def test_reported_models_find_their_picture(client, library):
    client.post("printer-catalog/sync")
    found = models(client)
    for serial, model in (("A", "C12"), ("B", "3DPrinter-X1-Carbon"), ("C", "?")):
        printer = {"name": serial, "model": model, "host": "h", "serial": serial}
        assert client.post("printers", json=dict(printer, code="1")).status_code == 201
    ids = [p["catalog_id"] for p in client.get("printers").json()["printers"]]
    p1s, x1c = found["Bambu Lab P1S"]["id"], found["Bambu Lab X1 Carbon"]["id"]
    assert ids == [p1s, x1c, None]


def test_backups_skip_the_printer_catalog():
    names = {t.name for t in backups.tables()}
    assert not {"printer_catalog", "printer_catalog_sources"} & names


def test_failed_model_files_keep_device_codes(client, library):
    files, _ = library
    client.post("printer-catalog/sync")
    files[raw("BBL/machine/Bambu Lab P1S.json")] = ValueError("flaky")
    files[raw("BBL.json")] = vendor("Bambulab", "Bambu Lab P1S", "Bambu Lab P2S")
    result = client.post("printer-catalog/sync").json()
    found = {e["full_name"]: e for e in result["models"]}
    # The vendor counts as failed: its stored models and codes stay.
    assert found["Bambu Lab P1S"]["model_id"] == "C12"
    assert "Bambu Lab P2S" not in found
    assert "BBL" in result["sources"][0]["message"]


def test_parent_segments_are_refused(client, library):
    files, calls = library
    files[raw("BBL.json")] = {
        "name": "Bambulab",
        "machine_model_list": [
            {"name": "Bambu Lab P1S", "sub_path": "../../secret.json"},
            {"name": "../Evil", "sub_path": "machine/x.json"},
        ],
    }
    found = models_after_sync(client)
    assert found["Bambu Lab P1S"]["model_id"] is None
    assert "../Evil" not in found
    assert not [c for c in calls if "secret" in c]


def models_after_sync(client):
    client.post("printer-catalog/sync")
    return models(client)


def test_failing_library_is_retried_after_a_pause(client, library, monkeypatch):
    files, _ = library
    files[ps.listing_url(REPO)] = ValueError("rate limited")
    client.post("printer-catalog/sync")
    db = next(app.dependency_overrides[database]())
    monkeypatch.setattr(ps, "attempted", None)
    assert ps.due(db)
    monkeypatch.setattr(ps, "attempted", time.monotonic())
    assert not ps.due(db)
    monkeypatch.setattr(ps, "attempted", time.monotonic() - ps.RETRY_SECONDS)
    assert ps.due(db)


def test_malformed_vendor_index_keeps_its_models(client, library):
    files, _ = library
    client.post("printer-catalog/sync")
    files[raw("Prusa.json")] = {"name": "Prusa", "machine_model_list": [{}, "x"]}
    result = client.post("printer-catalog/sync").json()
    assert "Prusa MK4S" in {e["full_name"] for e in result["models"]}
    assert "Prusa" in result["sources"][0]["message"]


def test_dot_vendor_names_are_skipped(client, library):
    files, calls = library
    files[ps.listing_url(REPO)].append({"name": "...json", "type": "file"})
    client.post("printer-catalog/sync")
    assert not [c for c in calls if "/profiles/.." in c]


def test_pictures_are_not_stored_on_a_replaced_model(client, library, monkeypatch):
    from sqlalchemy import update

    from app import models as m

    client.post("printer-catalog/sync")
    p1s = models(client)["Bambu Lab P1S"]
    real = ps.cover

    def replaced(configured, vendor, full_name):
        db = next(app.dependency_overrides[database]())
        db.execute(
            update(m.PrinterModel)
            .where(m.PrinterModel.id == p1s["id"])
            .values(ref="Other/Bambu Lab P1S", vendor="Other")
        )
        db.commit()
        return real(configured, vendor, full_name)

    monkeypatch.setattr(ps, "cover", replaced)
    url = f"printer-catalog/{p1s['id']}/image"
    assert client.get(url).status_code == 503
    db = next(app.dependency_overrides[database]())
    stored = db.get(m.PrinterModel, p1s["id"])
    assert stored.image is None and stored.image_status == ""


def test_picture_urls_are_bound_to_their_model(client, library):
    client.post("printer-catalog/sync")
    p1s = models(client)["Bambu Lab P1S"]
    url = f"printer-catalog/{p1s['id']}/image"
    assert client.get(url, params={"ref": p1s["ref"]}).content == PNG
    assert client.get(url, params={"ref": "BBL/Other"}).status_code == 404
    body = {"name": "A", "model": "C12", "host": "h", "serial": "A1", "code": "1"}
    assert client.post("printers", json=body).status_code == 201
    printer = client.get("printers").json()["printers"][0]
    assert (printer["catalog_id"], printer["catalog_model"]) == (p1s["id"], p1s["ref"])


def test_mobile_catalog_picture_for_unambiguous_short_name(client, library):
    files, _ = library
    p1s = models_after_sync(client)["Bambu Lab P1S"]
    body = {"name": "Workshop", "model": "P1S", "connection": "none"}
    assert client.post("printers", json=body).status_code == 201
    token = client.post("mobile/login", json=admin).json()["token"]
    client.cookies.clear()
    headers = {"Authorization": "Bearer " + token}
    p = client.get("printers", headers=headers).json()["printers"][0]
    assert (p["catalog_id"], p["catalog_model"]) == (p1s["id"], p1s["ref"])
    url = f"printer-catalog/{p['catalog_id']}/image"
    assert client.get(url).status_code == 401
    image = client.get(url, params={"ref": p["catalog_model"]}, headers=headers)
    assert image.content == PNG and image.headers["content-type"] == "image/png"

    files[raw("Prusa.json")] = vendor("Prusa", "Prusa MK4S", "Prusa P1S")
    assert client.post("printer-catalog/sync", headers=headers).status_code == 200
    p = client.get("printers", headers=headers).json()["printers"][0]
    assert p["catalog_id"] is None and p["catalog_model"] is None
