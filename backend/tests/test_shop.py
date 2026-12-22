"""Shop data at its boundaries: endpoints, refresh, backups and migrations."""

import io
import json
import os
import sqlite3
import subprocess
import sys
import threading
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import backups, bambu, offers
from app import models as m
from app.db import Base
from tests.test_api import admin
from tests.test_bambu import flight, offer, product_page

BACKEND = Path(__file__).parents[1]
BINARY = {"Content-Type": "application/octet-stream"}
PHOTO = "https://store.bblcdn.eu/photo.png"
SWATCH = "https://store.bblcdn.eu/swatch.png"


def add_products(client, *names):
    client.post("brands", json={"name": "Bambu Lab"})
    for name in names:
        body = {"brand_id": 1, "name": name, "material": "PLA", "colors": ["#ffffff"]}
        assert client.post("products", json=body).status_code == 201


def sign_in_reader(client):
    reader = dict(admin, username="viewer")
    client.post("users", json=dict(reader, role="reader"))
    client.post("login", json=reader)


# Endpoints


def test_assignment_overrides_opts_out_and_returns_to_automatic(client, monkeypatch):
    rows = {"12345": {"name": "PLA Basic - White", "series": "PLA Basic"}}
    monkeypatch.setattr(offers, "live", lambda cache: rows)
    add_products(client, "Basic")

    def assign(sku):
        return client.put("offers/1", json={"sku": sku}).status_code

    def current():
        return client.get("offers").json()["products"]["1"]

    assert assign("12345") == 204
    assert current() == {"sku": "12345", "manual": "12345"}
    assert assign("99999") == 422  # not in the shop
    assert assign("abc") == 422
    assert assign("-") == 204
    assert current() == {"sku": None, "manual": "-"}
    assert assign(None) == 204
    assert current()["manual"] is None
    assert client.put("offers/7", json={"sku": None}).status_code == 404
    sign_in_reader(client)
    assert assign("12345") == 403


def test_photo_falls_back_to_the_swatch(client, monkeypatch):
    row = {"name": "x", "photo": PHOTO, "swatch": SWATCH}
    monkeypatch.setattr(offers, "live", lambda cache: {"12345": row})

    def load(url):
        if url == PHOTO:
            raise OSError("gone")
        return b"webp"

    monkeypatch.setattr(bambu, "thumbnail", load)
    response = client.get("offers/12345/photo")
    assert response.status_code == 200 and response.content == b"webp"
    assert response.headers["content-type"] == "image/webp"
    assert client.get("offers/99999/photo").status_code == 404
    row["swatch"] = ""
    assert client.get("offers/12345/photo").status_code == 404
    client.post("logout")
    assert client.get("offers/12345/photo").status_code == 401


# Reading the shop


def test_occupied_image_slots_raise_busy_and_are_released(monkeypatch):
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(bambu, "image_slots", slots)
    monkeypatch.setattr(bambu, "IMAGE_WAIT_SECONDS", 0.01)
    monkeypatch.setattr(bambu, "download_thumbnail", lambda url: b"webp")
    bambu.thumbnail.cache_clear()
    with slots, pytest.raises(bambu.Busy):
        bambu.thumbnail(PHOTO)
    # Busy is not cached, and a finished download frees its slot.
    assert bambu.thumbnail(PHOTO) == b"webp"
    assert bambu.thumbnail(SWATCH) == b"webp"
    bambu.thumbnail.cache_clear()


def test_oversize_pages_are_refused(monkeypatch):
    size = 10_000_000

    def answer(request, timeout):
        return io.BytesIO(b"x" * size)

    monkeypatch.setattr(bambu.opener, "open", answer)
    assert len(bambu.fetch("pages/filament-sale")) == size
    size += 1
    with pytest.raises(ValueError):
        bambu.fetch("pages/filament-sale")


def test_partial_refresh_keeps_failed_products(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'shop.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(bambu, "engine", engine)
    stop = threading.Event()
    monkeypatch.setattr(stop, "wait", lambda seconds: False)
    slugs = ("petg-hf", "pla-basic")
    index = {"products": [{"seoCode": s, "bulkSaleText": "x"} for s in slugs]}
    pages = {
        "pages/filament-sale": flight(index),
        "products/petg-hf": product_page([offer("223456")]),
        "products/pla-basic": product_page([offer("123456")]),
    }
    monkeypatch.setattr(bambu, "fetch", pages.__getitem__)
    assert bambu.refresh(stop) is True
    del pages["products/petg-hf"]
    pages["products/pla-basic"] = product_page([offer("123456", "12.99")])
    assert bambu.refresh(stop) is True
    with Session(engine) as db:
        cache = db.get(m.ShopCache, 1)
        assert cache.errors == 1
        assert cache.offers["123456"]["price"] == 1299
        assert cache.offers["223456"]["price"] == 1699
        assert not cache.offers["223456"].get("stale")
    engine.dispose()


# Backups


def unpack(client):
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        return json.loads(archive.read("database.json"))


def restore(client, obj):
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    raw = backups.cipher().encrypt(buf.getvalue())
    code = client.post("restore", content=raw, headers=BINARY).status_code
    client.post("login", json=admin)
    return code


def fill_shop(client, monkeypatch):
    rows = {
        "12345": {
            "name": "Green",
            "series": "PLA Basic",
            "url": "https://eu.store.bambulab.com/x",
        }
    }
    monkeypatch.setattr(offers, "live", lambda cache: rows)
    watch = client.put("offers/12345/watch", json={"target": 1500})
    line = client.put("shopping/bambu/12345", json={"quantity": 3})
    assert watch.status_code == line.status_code == 204


def test_backup_brings_back_watches_and_shopping_only_lines(client, monkeypatch):
    fill_shop(client, monkeypatch)
    obj = unpack(client)
    client.put("offers/12345/watch", json={})
    client.put("shopping/bambu/12345", json={"quantity": 0})
    assert restore(client, obj) == 200
    watch = {"target": 1500, "restock": False, "name": "Green"}
    assert client.get("offers").json()["watches"] == {"12345": watch}
    lines = client.get("overview").json()["shopping"]
    assert [(i["sku"], i["need"]) for i in lines] == [("12345", 3)]


def test_version_5_backup_folds_product_alerts_into_watches(client, monkeypatch):
    fill_shop(client, monkeypatch)
    add_products(client, "A", "B", "Opted out", "No alert")
    obj = unpack(client)
    obj["version"] = 5
    del obj["tables"]["shop_watches"]
    alerts = [
        ("12345", 1200, False),
        ("12345", 1400, True),
        ("-", 900, True),
        ("54321", None, False),
    ]
    for row, (sku, target, restock) in zip(
        obj["tables"]["products"], alerts, strict=True
    ):
        row.update(bambu_sku=sku, bambu_target=target, bambu_restock=restock)
    assert restore(client, obj) == 200
    # The highest target and any restock request win; "-" is no variant.
    watch = {"target": 1400, "restock": True, "name": "A"}
    assert client.get("offers").json()["watches"] == {"12345": watch}
    assert len(client.get("overview").json()["shopping"]) == 1


def test_version_4_backup_starts_without_shop_entries(client, monkeypatch):
    add_products(client, "A")
    obj = unpack(client)
    obj["version"] = 4
    del obj["tables"]["shop_watches"], obj["tables"]["shop_items"]
    for row in obj["tables"]["products"]:
        del row["bambu_sku"], row["shopping_extra"]
    fill_shop(client, monkeypatch)
    assert restore(client, obj) == 200
    assert client.get("offers").json()["watches"] == {}
    assert client.get("overview").json()["shopping"] == []
    assert len(client.get("products").json()) == 1


# Migrations


def alembic(database, *args):
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{database.as_posix()}")
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        check=False,
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


def test_watch_migration_moves_alerts_both_ways(tmp_path):
    database = tmp_path / "migrate.db"

    def query(sql):
        connection = sqlite3.connect(database)
        try:
            with connection:
                return connection.execute(sql).fetchall()
        finally:
            connection.close()

    alembic(database, "upgrade", "c18677e91d22")
    query("INSERT INTO brands (id, name, website, tare) VALUES (1, 'Bambu Lab', '', 0)")
    required = [
        name
        for _, name, _, notnull, default, key in query("PRAGMA table_info(products)")
        if notnull and default is None and not key
    ]
    values = {"brand_id": "1", "colors": "'[]'", "diameter": "1.75", "density": "1.24"}
    alerts = [("12345", 1200, 0), ("12345", 1400, 1), ("-", 900, 1), ("54321", None, 0)]
    for number, (sku, target, restock) in enumerate(alerts, 1):
        row = {name: values.get(name, f"'P{number}'") for name in required}
        row |= {"id": number, "bambu_sku": f"'{sku}'"}
        row |= {"bambu_target": target or "NULL", "bambu_restock": restock}
        query(
            f"INSERT INTO products ({', '.join(row)}) "
            f"VALUES ({', '.join(map(str, row.values()))})"
        )

    alembic(database, "upgrade", "ee7a60bf91da")
    watches = "SELECT sku, name, target, restock FROM shop_watches"
    assert query(watches) == [("12345", "P1", 1400, 1)]

    alembic(database, "downgrade", "c18677e91d22")
    assert query(
        "SELECT id, bambu_target, bambu_restock FROM products ORDER BY id"
    ) == [(1, 1400, 1), (2, 1400, 1), (3, None, 0), (4, None, 0)]
