"""Own empty spools: a named list of weights to pick a spool's tare from."""

import json
import sqlite3

import pytest

from tests.test_shop import BINARY, alembic, restore, sign_in_reader, unpack

PRINTED = {"name": "Printed PETG", "tare": 180, "notes": "15 % infill"}


def add(client, **changes):
    return client.post("empties", json=PRINTED | changes)


def test_empties_are_stored_changed_and_removed(client):
    created = add(client)
    assert created.status_code == 201
    row = created.json()
    assert row == {"id": 1, **PRINTED}
    assert client.get("empties").json() == [row]
    changed = client.put("empties/1", json={"name": "Printed PLA", "tare": 165.5})
    assert changed.json() == {
        "id": 1,
        "name": "Printed PLA",
        "tare": 165.5,
        "notes": "",
    }
    assert client.delete("empties/1").status_code == 204
    assert client.get("empties").json() == []
    # A stale page must not edit another entry under a reused id.
    assert add(client).json()["id"] == 2


@pytest.mark.parametrize("tare", [0, -1, None, "heavy"])
def test_an_empty_spool_needs_a_weight(client, tare):
    response = add(client, tare=tare)
    assert response.status_code == 422
    assert response.json() == {"fields": ["tare"]}


def test_names_of_empties_are_unique(client):
    add(client)
    response = add(client, tare=200)
    assert response.status_code == 409
    assert response.json()["detail"] == "conflict_duplicate"


def test_readers_see_empties_but_cannot_change_them(client):
    add(client)
    sign_in_reader(client)
    assert len(client.get("empties").json()) == 1
    assert add(client, name="Other").status_code == 403
    assert client.delete("empties/1").status_code == 403


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_export_and_import_reuse_empties_by_name(client, fmt):
    add(client)
    raw = client.get(f"export/{fmt}").content
    url = f"import/{fmt}?preview=false"
    again = client.post(url, headers=BINARY, content=raw)
    assert again.status_code == 200 and again.json()["empties"] == 1
    assert len(client.get("empties").json()) == 1
    client.delete("empties/1")
    assert client.post(url, headers=BINARY, content=raw).status_code == 200
    (row,) = client.get("empties").json()
    assert {key: row[key] for key in PRINTED} == PRINTED


def test_exports_made_before_empties_still_import(client):
    data = {
        "brands": [{"id": 1, "name": "B"}],
        "locations": [],
        "products": [],
        "spools": [],
    }
    response = client.post(
        "import/json?preview=false", headers=BINARY, content=json.dumps(data)
    )
    assert response.status_code == 200
    assert client.get("brands").json()[0]["name"] == "B"
    del data["spools"]
    response = client.post("import/json", headers=BINARY, content=json.dumps(data))
    assert response.status_code == 422


def test_backups_keep_empties(client):
    add(client)
    obj = unpack(client)
    client.delete("empties/1")
    assert restore(client, obj) == 200
    assert client.get("empties").json() == [{"id": 1, **PRINTED}]


def test_only_older_backups_may_lack_empties(client):
    obj = unpack(client)
    del obj["tables"]["empties"]
    assert restore(client, obj) == 422
    obj["version"] = 6
    assert restore(client, obj) == 200
    assert client.get("empties").json() == []


def test_migration_adds_and_drops_empties(tmp_path):
    database = tmp_path / "migrate.db"

    def tables():
        connection = sqlite3.connect(database)
        try:
            return {
                name
                for (name,) in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            connection.close()

    alembic(database, "upgrade", "head")
    assert "empties" in tables()
    alembic(database, "check")
    alembic(database, "downgrade", "ee7a60bf91da")
    assert "empties" not in tables()
