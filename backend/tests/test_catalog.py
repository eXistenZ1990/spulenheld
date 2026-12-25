import io
import time
import urllib.error
from email.message import Message

import pytest
from sqlalchemy.exc import OperationalError

from app import backups
from app import catalogsync as cs
from app.db import database
from app.main import app
from tests.test_api import admin

OFD = "https://ofd.example/spoolman/filaments.json"
SPOOLMANDB = "https://smdb.example/filaments.json"


def spool(**overrides):
    item = {
        "id": "ofd_1",
        "manufacturer": "Bambu Lab",
        "name": "PLA Basic Jade White",
        "material": "PLA",
        "density": 1.26,
        "weight": 1000.0,
        "spool_weight": 250.0,
        "diameter": 1.75,
        "color_hex": "FFFFFF",
        "color_hexes": None,
        "extruder_temp": 220,
        "bed_temp": 60,
        "finish": None,
        "translucent": False,
        "glow": False,
    }
    return {**item, **overrides}


BLACK = {"name": "PETG HF Black", "material": "PETG", "color_hex": "000000"}


@pytest.fixture
def sources(monkeypatch):
    feeds: dict = {
        OFD: [
            spool(),
            spool(id="ofd_2", **{**BLACK, "color_hex": "000"}),  # invalid color
            spool(id="ofd_5", **BLACK),
            spool(id="ofd_6", **BLACK),  # same spool under another id: merged
            spool(id="ofd_3", diameter=3.0),  # unsupported diameter
            spool(id="ofd_4", density="heavy"),  # invalid number
            "not an object",
        ],
        SPOOLMANDB: [
            # The first source already covers this manufacturer: dropped.
            spool(id="bambulab_pla", manufacturer="BambuLab", name="Jade White"),
            spool(
                id="acme_pla_red",
                manufacturer="Acme",
                name="Red",
                color_hex="FF0000",
                spool_weight=None,
                extruder_temp_range=[200, 230],
            ),
        ],
    }

    def fake(url):
        if isinstance(feeds[url], Exception):
            raise feeds[url]
        return feeds[url]

    monkeypatch.setenv("CATALOG_URLS", f"{OFD},{SPOOLMANDB},http://insecure.example")
    monkeypatch.setattr(cs, "fetch", fake)
    return feeds


def find(client, q):
    return client.get("catalog", params={"q": q}).json()


def use(client, ref):
    return client.post("catalog/use", json={"ref": ref})


def login_as(client, role):
    user = {"username": role + "-user", "password": "testing-only-123"}
    assert client.post("users", json=dict(user, role=role)).status_code == 201
    client.post("logout")
    assert client.post("login", json=user).status_code == 200


def session(client):
    return next(app.dependency_overrides[database]())


def test_parse_rejects_incomplete_or_unstorable_records():
    assert cs.parse("x", spool(color_hex="nope")) is None
    assert cs.parse("x", spool(manufacturer="")) is None
    assert cs.parse("x", spool(weight=True)) is None
    assert cs.parse("x", spool(manufacturer="Bad\x00Name")) is None
    assert cs.parse("x", spool(name="Broken \ud800")) is None
    row = cs.parse("x", spool(color_hexes=["AABBCC", "112233FF"]))
    assert row is not None
    assert row["colors"] == ["#aabbcc", "#112233"]
    assert row["ref"] == "x:ofd_1"
    assert (row["nozzle_min"], row["nozzle_max"]) == (220, 220)


def test_sources_are_https_and_get_distinct_keys(monkeypatch):
    monkeypatch.setenv(
        "CATALOG_URLS",
        "http://a.example, https://b.example/x.json,https://b.example/x.json",
    )
    assert cs.urls() == ["https://b.example/x.json"]
    monkeypatch.delenv("CATALOG_URLS")
    assert cs.urls() == list(cs.DEFAULT_URLS)
    keys = cs.source_keys(
        ["https://m.example/a.json", "https://m.example/b.json", "https://o.example/c"]
    )
    assert keys == {
        "https://m.example/a.json": "m.example/a.json",
        "https://m.example/b.json": "m.example/b.json",
        "https://o.example/c": "o.example",
    }


def test_manufacturer_keys_keep_unicode_names_apart():
    assert cs.norm("Bambu Lab") == cs.norm("BAMBU-LAB")
    assert cs.norm("Ölwerk") == cs.norm("ÖLWERK")
    assert cs.norm("日本") != cs.norm("中国")
    assert cs.norm("…") != cs.norm("—")


def test_merge_is_independent_of_feed_order():
    one = cs.parse("s", spool(id="b"))
    two = cs.parse("s", spool(id="a"))
    other = cs.parse("s", spool(id="c", extruder_temp=240))  # differs: kept apart
    for rows in ([one, two, other], [other, two, one]):
        merged = cs.merge([rows])[0]
        assert sorted((r["ref"], r["aliases"]) for r in merged) == [
            ("s:a", ["s:b"]),
            ("s:c", []),
        ]


def test_sync_search_and_use(client, sources):
    assert client.post("catalog/sync").status_code == 200
    info = client.get("catalog/info").json()
    assert info["enabled"] and info["count"] == 3
    assert [s["count"] for s in info["sources"]] == [2, 1]
    assert info["sources"][0]["url"] == OFD
    assert {x["name"] for x in info["manufacturers"]} == {"Bambu Lab", "Acme"}

    found = find(client, "basic white")
    assert [e["name"] for e in found] == ["PLA Basic Jade White"]
    assert find(client, "%") == []
    black = find(client, "petg black")[0]
    assert black["ref"] == "ofd.example:ofd_5"
    acme = client.get("catalog", params={"manufacturer": "Acme"}).json()[0]

    picked = use(client, found[0]["ref"]).json()
    assert picked == {"product_id": 1, "initial": 1000.0, "tare": 250.0, "price": None}
    assert use(client, found[0]["ref"]).json()["product_id"] == 1
    product = client.get("products/1").json()
    assert product["colors"] == ["#ffffff"]
    assert product["nozzle_min"] == 220
    assert client.get("brands").json()[0]["tare"] == 250.0

    other = use(client, acme["ref"]).json()
    assert other["tare"] == 0  # unknown spool weight falls back to the brand
    assert client.get(f"products/{other['product_id']}").json()["nozzle_max"] == 230
    body = {"product_id": 1, "initial": 1000, "remaining": 1000, "tare": 250}
    assert client.post("spools", json=body).status_code == 201
    response = use(client, "ofd.example:missing")
    assert response.status_code == 404
    assert response.json()["detail"] == "catalog_stale"


def test_lines_and_colors_of_one_manufacturer(client, sources):
    sources[OFD] += [
        spool(id="ofd_7", name="PLA Basic Black", color_hex="000000"),
        spool(id="ofd_8", name="PLA Basic Black", color_hex="000000", weight=250.0),
        spool(id="ofd_9", name="PLA Matte Black", color_hex="111111", finish="matte"),
    ]
    client.post("catalog/sync")

    lines = client.get("catalog/lines", params={"manufacturer": "Bambu Lab"}).json()
    assert lines == [
        {"material": "PETG", "line": "PETG HF", "count": 1},
        {"material": "PLA", "line": "PLA Basic", "count": 3},
        {"material": "PLA", "line": "PLA Matte", "count": 1},
    ]
    acme = client.get("catalog/lines", params={"manufacturer": "Acme"}).json()
    assert acme == [{"material": "PLA", "line": "PLA", "count": 1}]
    assert client.get("catalog/lines", params={"manufacturer": "Nobody"}).json() == []
    assert client.get("catalog/lines").status_code == 422

    basic = {"manufacturer": "Bambu Lab", "material": "PLA", "line": "PLA Basic"}
    colors = client.get("catalog", params=basic).json()
    assert [(e["color"], e["weight"]) for e in colors] == [
        ("Black", 250.0),
        ("Black", 1000.0),
        ("Jade White", 1000.0),
    ]
    assert colors[0]["line"] == "PLA Basic"
    assert colors[0]["name"] == "PLA Basic Black"
    assert client.get("catalog", params={**basic, "limit": 1}).json() == colors[:1]
    assert client.get("catalog", params={**basic, "line": "PLA Nope"}).json() == []
    assert client.get("catalog", params={**basic, "material": "PETG"}).json() == []
    assert "line" not in find(client, "jade")[0]
    assert client.get("catalog", params={**basic, "limit": 501}).status_code == 422
    no_maker = client.get("catalog", params={"line": "PLA Basic"})
    assert no_maker.status_code == 422
    petg = client.get("catalog", params={"q": "black", "material": "PETG"}).json()
    assert [e["name"] for e in petg] == ["PETG HF Black"]


def test_reused_product_returns_its_price_and_current_brand(client, sources):
    client.post("catalog/sync")
    ref = find(client, "jade")[0]["ref"]
    product_id = use(client, ref).json()["product_id"]
    client.post("brands", json={"name": "Renamed", "tare": 180})
    product = client.get(f"products/{product_id}").json()
    product.pop("id")
    product.update(brand_id=2, price=24.5)
    assert client.put(f"products/{product_id}", json=product).status_code == 200
    client.put("brands/1", json={"name": "Old Bambu", "tare": 250})
    sources[OFD][0] = spool(spool_weight=None)
    client.post("catalog/sync")

    again = use(client, ref).json()
    assert again == {
        "product_id": product_id,
        "initial": 1000.0,
        "tare": 180,
        "price": 24.5,
    }
    assert [b["name"] for b in client.get("brands").json()] == ["Renamed", "Old Bambu"]


def test_references_survive_reordering_and_new_duplicates(client, sources):
    client.post("catalog/sync")
    jade = find(client, "jade")[0]
    product_id = use(client, jade["ref"]).json()["product_id"]
    # Upstream reorders the feed and lists the same spool under a smaller id.
    sources[OFD] = [spool(id="ofd_5", **BLACK), spool(id="ofd_0"), spool()]
    client.post("catalog/sync")

    moved = find(client, "jade")[0]
    assert moved["ref"] == "ofd.example:ofd_0"
    assert use(client, jade["ref"]).json()["product_id"] == product_id
    assert use(client, moved["ref"]).json()["product_id"] == product_id


def test_unchanged_entries_keep_their_id(client, sources):
    client.post("catalog/sync")
    before = {e["ref"]: e["id"] for e in client.get("catalog").json()}
    sources[OFD] = list(reversed(sources[OFD]))
    client.post("catalog/sync")
    after = {e["ref"]: e["id"] for e in client.get("catalog").json()}
    assert before == after


@pytest.mark.parametrize(
    ("feed", "message"),
    [
        ([], "empty feed"),
        (["junk", {"id": 1}], "no valid records"),
        (OSError("offline"), "offline"),
    ],
)
def test_broken_feeds_keep_previous_entries(client, sources, feed, message):
    assert client.post("catalog/sync").status_code == 200
    sources[OFD] = feed
    assert client.post("catalog/sync").status_code == 200
    info = client.get("catalog/info").json()
    assert info["count"] == 3
    assert info["sources"][0]["status"] == "error"
    assert info["sources"][0]["message"] == message
    assert info["sources"][0]["synced"] is not None


def test_sharp_shrink_needs_force(client, sources):
    sources[OFD] = [spool(id=f"ofd_{i}", name=f"PLA {i}") for i in range(10)]
    client.post("catalog/sync")
    sources[OFD] = sources[OFD][:3]
    client.post("catalog/sync")
    info = client.get("catalog/info").json()
    assert info["sources"][0]["message"] == "feed shrank from 10 to 3 entries"
    assert info["count"] == 11
    client.post("catalog/sync", params={"force": True})
    assert client.get("catalog/info").json()["count"] == 4


def test_feeds_on_one_host_fail_independently(client, monkeypatch):
    first, second = "https://m.example/a.json", "https://m.example/b.json"
    feeds = {first: [spool()], second: [spool(id="x", manufacturer="Acme")]}

    def fake(url):
        if isinstance(feeds[url], Exception):
            raise feeds[url]
        return feeds[url]

    monkeypatch.setenv("CATALOG_URLS", f"{first},{second}")
    monkeypatch.setattr(cs, "fetch", fake)
    client.post("catalog/sync")
    feeds[first] = OSError("down")
    feeds[second] = [
        spool(id="x", manufacturer="Acme"),
        spool(id="y", manufacturer="Zed"),
    ]
    client.post("catalog/sync")
    assert [s["count"] for s in client.get("catalog/info").json()["sources"]] == [1, 2]


def test_database_errors_keep_the_mirror(client, sources, monkeypatch):
    client.post("catalog/sync")

    def broken(db, rows):
        raise OperationalError("insert", {}, Exception("disk full"))

    monkeypatch.setattr(cs, "store", broken)
    assert client.post("catalog/sync").status_code == 200
    info = client.get("catalog/info").json()
    assert info["count"] == 3
    assert {s["status"] for s in info["sources"]} == {"error"}
    assert [s["count"] for s in info["sources"]] == [2, 1]


def test_disabled_catalog_is_kept_but_not_offered(client, sources, monkeypatch):
    client.post("catalog/sync")
    ref = find(client, "jade")[0]["ref"]
    monkeypatch.setenv("CATALOG_URLS", "")
    assert client.post("catalog/sync").json()["detail"] == "catalog_disabled"
    assert use(client, ref).status_code == 409
    assert find(client, "jade") == []
    assert client.get("catalog/lines", params={"manufacturer": "Acme"}).json() == []
    info = client.get("catalog/info").json()
    assert not info["enabled"] and info["count"] == 3


def test_roles(client, sources):
    client.post("catalog/sync")
    ref = find(client, "jade")[0]["ref"]
    login_as(client, "user")
    assert client.post("catalog/sync").status_code == 403
    source = client.get("catalog/info").json()["sources"][0]
    assert source == {
        "name": "ofd.example",
        "synced": source["synced"],
        "count": 2,
        "status": "ok",
    }
    client.post("logout")
    client.post("login", json=admin)
    login_as(client, "reader")
    assert use(client, ref).status_code == 403


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class Opener:
    def __init__(self, answers):
        self.answers = answers
        self.seen = []

    def open(self, request, timeout):
        self.seen.append(request.full_url)
        answer = self.answers.pop(0)
        if isinstance(answer, tuple):
            headers = Message()
            headers["Location"] = answer[1]
            raise urllib.error.HTTPError(
                request.full_url, answer[0], "moved", headers, io.BytesIO(b"x" * 10)
            )
        return Response(answer)


def test_redirects_must_stay_on_https(monkeypatch):
    opener = Opener([(302, "/v2/feed.json"), b'[{"id": 1}]'])
    monkeypatch.setattr(cs, "OPENER", opener)
    assert cs.fetch("https://a.example/feed.json") == [{"id": 1}]
    assert opener.seen[-1] == "https://a.example/v2/feed.json"

    monkeypatch.setattr(cs, "OPENER", Opener([(301, "http://a.example/feed.json")]))
    with pytest.raises(ValueError, match="https"):
        cs.fetch("https://a.example/feed.json")
    monkeypatch.setattr(cs, "OPENER", Opener([(302, "https://a.example/")] * 9))
    with pytest.raises(ValueError, match="redirects"):
        cs.fetch("https://a.example/feed.json")
    monkeypatch.setattr(cs, "OPENER", Opener([(404, "")]))
    with pytest.raises(urllib.error.HTTPError):
        cs.fetch("https://a.example/feed.json")


def test_downloads_are_size_limited(monkeypatch):
    monkeypatch.setattr(cs, "MAX_BYTES", 10)
    monkeypatch.setattr(cs, "READ_CHUNK", 4)
    monkeypatch.setattr(cs, "OPENER", Opener([b"[" + b"1," * 20 + b"1]"]))
    with pytest.raises(ValueError, match="too large"):
        cs.fetch("https://a.example/feed.json")


def test_a_trickling_download_ends_at_the_deadline(monkeypatch):
    clock = [0.0]

    class Trickle(Response):
        def read(self, size=-1):
            raise AssertionError("read() waits for the whole chunk")

        def read1(self, size=-1):
            clock[0] += 10  # one byte every ten seconds
            return b"1"

    class Slow(Opener):
        def open(self, request, timeout):
            return Trickle()

    monkeypatch.setattr(cs.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cs, "OPENER", Slow([]))
    with pytest.raises(TimeoutError):
        cs.fetch_bytes("https://a.example/feed.json")
    assert clock[0] <= cs.DEADLINE_SECONDS + 10


def test_a_stalled_download_is_cut_at_the_deadline(monkeypatch):
    import socket
    import types

    near, far = socket.socketpair()

    class Stalled(Response):
        # A server that sends nothing: one receive would wait 30 s or more.
        fp = types.SimpleNamespace(raw=types.SimpleNamespace(_sock=near))

        def read1(self, size=-1):
            return near.recv(size)

    class Slow(Opener):
        def open(self, request, timeout):
            return Stalled()

    monkeypatch.setattr(cs, "DEADLINE_SECONDS", 0.3)
    monkeypatch.setattr(cs, "OPENER", Slow([]))
    started = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            cs.fetch_bytes("https://a.example/feed.json")
    finally:
        near.close()
        far.close()
    assert time.monotonic() - started < 5


def test_restore_keeps_the_catalog(client, sources):
    client.post("catalog/sync")
    data = client.get("backups/" + client.post("backups").json()["name"]).content
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("restore", content=data, headers=headers).status_code == 200
    client.post("login", json=admin)
    assert client.get("catalog/info").json()["count"] == 3


def test_backups_skip_the_catalog():
    names = {t.name for t in backups.tables()}
    assert not names & {"catalog", "catalog_sources"}
    assert "products" in names


def test_due_checks_each_source(client, sources, monkeypatch):
    client.post("catalog/sync")
    db = session(client)
    monkeypatch.setenv("CATALOG_HOURS", "24")
    assert not cs.due(db)
    monkeypatch.setenv("CATALOG_URLS", OFD + ",https://new.example/x.json")
    assert cs.due(db)  # a source that never synced is due
    monkeypatch.setenv("CATALOG_URLS", OFD)
    assert not cs.due(db)
    monkeypatch.setenv("CATALOG_HOURS", "-1")
    assert cs.due(db)
    db.close()


def test_a_failing_source_waits_before_the_next_attempt(client, sources, monkeypatch):
    from app import models as m

    client.post("catalog/sync")
    db = session(client)
    monkeypatch.setenv("CATALOG_HOURS", "24")
    source = db.scalars(m.CatalogSource.__table__.select()).first()
    db.execute(m.CatalogSource.__table__.update().values(synced=None, status="error"))
    db.commit()
    clock = [5000.0]
    monkeypatch.setattr(cs.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cs, "attempted", clock[0])
    # A refused feed is not downloaded again every hour.
    assert source is not None and not cs.due(db)
    clock[0] += cs.RETRY_SECONDS
    assert cs.due(db)
    db.close()


def test_used_entries_split_line_color_and_finish(client, sources):
    sources[OFD] += [
        spool(id="ofd_7", name="PLA Basic Black", color_hex="000000"),
        spool(id="ofd_9", name="PLA Matte Black", color_hex="111111", finish="matte"),
        spool(id="ofd_10", name="PLA Matte Ivory White", finish="matte"),
        spool(id="ofd_11", name="PLA Basic Blue", color_hex="0000FF", finish="glossy"),
    ]
    sources[SPOOLMANDB][1]["finish"] = "matte"
    client.post("catalog/sync")

    def product(ref):
        product_id = use(client, ref).json()["product_id"]
        found = client.get(f"products/{product_id}").json()
        return found["name"], found["variant"], found["color_name"]

    assert product("ofd.example:ofd_1") == ("PLA Basic", "", "Jade White")
    assert product("ofd.example:ofd_10") == ("PLA Matte", "", "Ivory White")
    assert product("ofd.example:ofd_11") == ("PLA Basic", "Glossy", "Blue")
    # SpoolmanDB names are colors only: material and finish form the line.
    acme = client.get("catalog", params={"manufacturer": "Acme"}).json()[0]
    assert product(acme["ref"]) == ("PLA Matte", "", "Red")
    # Existing products are matched by reference and left as they are.
    assert use(client, "ofd.example:ofd_1").json()["product_id"] == 1


def test_an_interrupted_refresh_is_due_again(client, sources, monkeypatch):
    client.post("catalog/sync")
    monkeypatch.setenv("CATALOG_HOURS", "24")
    execute = cs.insert

    def broken(table):
        raise OperationalError("insert", {}, Exception("disk full"))

    # Every entry gets a new reference: the old ones go before the insert fails.
    sources[OFD] = [spool(id=f"new_{i}", name=f"New {i}") for i in range(3)]
    monkeypatch.setattr(cs, "insert", broken)
    client.post("catalog/sync")
    db = session(client)
    assert cs.due(db)
    db.rollback()
    # The shrink check still compares with the last complete refresh.
    monkeypatch.setattr(cs, "insert", execute)
    sources[OFD] = []
    client.post("catalog/sync")
    assert cs.due(db)
    db.rollback()
    sources[OFD] = [spool(id=f"new_{i}", name=f"New {i}") for i in range(3)]
    client.post("catalog/sync")
    assert not cs.due(db)
    db.close()
    assert client.get("catalog/info").json()["count"] == 4


def test_the_shrink_check_uses_the_last_complete_refresh(client, sources, monkeypatch):
    from app import models as m

    sources[OFD] = [spool(id=f"ofd_{i}", name=f"PLA {i}") for i in range(10)]
    client.post("catalog/sync")
    db = session(client)
    db.execute(m.CatalogEntry.__table__.delete())  # as after an interruption
    db.commit()
    db.close()
    sources[OFD] = sources[OFD][:3]
    client.post("catalog/sync")
    message = client.get("catalog/info").json()["sources"][0]["message"]
    assert message == "feed shrank from 10 to 3 entries"


@pytest.mark.parametrize("failed_before", [False, True])
def test_the_first_import_is_offered_once_it_is_complete(
    client, sources, monkeypatch, failed_before
):
    if failed_before:
        feeds = dict(sources)
        sources.update(dict.fromkeys(feeds, OSError("offline")))
        client.post("catalog/sync")
        sources.update(feeds)
    seen = []
    release = cs.release

    def watched(db):
        release(db)
        info = client.get("catalog/info").json()
        seen.append((info["count"], info["manufacturers"]))

    monkeypatch.setattr(cs, "WRITE_CHUNK", 1)
    monkeypatch.setattr(cs, "chunks", lambda items: ([item] for item in items))
    monkeypatch.setattr(cs, "release", watched)
    db = session(client)
    assert cs.sync(db)
    db.close()
    # The picker stops asking as soon as it sees entries.
    assert seen and set(map(str, seen)) == {"(0, [])"}
    assert client.get("catalog/info").json()["count"] == 3


def test_a_failed_download_keeps_the_size_to_compare_with(client, sources):
    from app import models as m

    sources[OFD] = [spool(id=f"ofd_{i}", name=f"PLA {i}") for i in range(10)]
    client.post("catalog/sync")
    db = session(client)
    db.execute(m.CatalogEntry.__table__.delete())  # as after an interruption
    db.commit()
    db.close()
    sources[OFD] = OSError("down")
    client.post("catalog/sync")
    sources[OFD] = [spool(id=f"ofd_{i}", name=f"PLA {i}") for i in range(3)]
    client.post("catalog/sync")
    message = client.get("catalog/info").json()["sources"][0]["message"]
    assert message == "feed shrank from 10 to 3 entries"
