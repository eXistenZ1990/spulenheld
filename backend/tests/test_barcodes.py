import pytest


@pytest.fixture
def make(client):
    brand = client.post("brands", json={"name": "Brand"}).json()

    def create(**extra):
        body = {"brand_id": brand["id"], "name": "Basic", "material": "PLA"}
        return client.post("products", json={"colors": ["#001122"], **body, **extra})

    return create


def test_products_store_barcodes_and_reject_invalid_or_duplicate_codes(make):
    first = make(barcodes=["4012345678901"])
    assert first.status_code == 201
    assert first.json()["barcodes"] == ["4012345678901"]
    assert make(barcodes=["12AB5678"]).status_code == 422
    assert make(barcodes=["1234567"]).status_code == 422
    # Full-width digits would never match a scanned code.
    full_width = "".join(chr(0xFF10 + int(d)) for d in "12345670")
    assert make(barcodes=[full_width]).status_code == 422
    # A UPC-A code equals its EAN-13 form with a leading zero.
    assert make(barcodes=["012345678905", "12345678905"]).status_code == 422
    assert make(barcodes=["04012345678901"]).status_code == 409
    assert make().json()["barcodes"] == []


def test_scanned_codes_are_added_once_and_never_to_two_products(client, make):
    pla = make().json()
    petg = make(material="PETG").json()
    url = f"products/{pla['id']}/barcodes"
    added = client.post(url, json={"code": "4012345678901"})
    assert added.json()["barcodes"] == ["4012345678901"]
    repeated = client.post(url, json={"code": "04012345678901"})
    assert repeated.json()["barcodes"] == ["4012345678901"]
    other = f"products/{petg['id']}/barcodes"
    assert client.post(other, json={"code": "4012345678901"}).status_code == 409
    assert client.post(url, json={"code": "abc"}).status_code == 422
    missing = client.post("products/999/barcodes", json={"code": "12345670"})
    assert missing.status_code == 404
    edit = {k: v for k, v in pla.items() if k != "id"}
    edit["barcodes"] = ["4012345678901", "12345670"]
    saved = client.put(f"products/{pla['id']}", json=edit)
    assert saved.json()["barcodes"] == ["4012345678901", "12345670"]


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_exports_with_barcodes_import_without_duplicating_codes(client, make, fmt):
    make(barcodes=["4012345678901", "12345670"])
    raw = client.get("export/" + fmt).content
    result = client.post(
        "import/" + fmt + "?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=raw,
    )
    assert result.status_code == 200 and result.json()["products"] == 1
    original, copy = sorted(client.get("products").json(), key=lambda p: p["id"])
    assert original["barcodes"] == ["4012345678901", "12345670"]
    assert copy["barcodes"] == []
    edit = {k: v for k, v in copy.items() if k != "id"}
    assert client.put(f"products/{copy['id']}", json=edit).status_code == 200


def test_csv_import_keeps_barcodes_for_a_fresh_product(client, make):
    make(barcodes=["4012345678901", "12345670"])
    raw = client.get("export/csv").content
    client.delete("products/1")
    result = client.post(
        "import/csv?preview=false",
        headers={"Content-Type": "application/octet-stream"},
        content=raw,
    )
    assert result.status_code == 200
    assert client.get("products").json()[0]["barcodes"] == [
        "4012345678901",
        "12345670",
    ]


def test_readers_cannot_add_barcodes(client, make):
    pla = make().json()
    reader = {"username": "guest", "password": "testing-only-123"}
    assert client.post("users", json=dict(reader, role="reader")).status_code == 201
    client.post("logout")
    assert client.post("login", json=reader).status_code == 200
    url = f"products/{pla['id']}/barcodes"
    assert client.post(url, json={"code": "12345670"}).status_code == 403


def test_edits_without_barcodes_keep_codes_learned_meanwhile(client, make):
    product = make().json()
    url = f"products/{product['id']}"
    client.post(url + "/barcodes", json={"code": "4012345678901"})
    edit = {k: v for k, v in product.items() if k not in ("id", "barcodes")}
    saved = client.put(url, json={**edit, "price": 19.9})
    assert saved.status_code == 200
    assert saved.json()["barcodes"] == ["4012345678901"]
    cleared = client.put(url, json={**edit, "barcodes": []})
    assert cleared.json()["barcodes"] == []
