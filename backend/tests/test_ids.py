from test_users import admin, env  # noqa: F401 - shared app fixture


def test_deleted_places_products_and_brands_never_lend_their_id(env):  # noqa: F811
    c, _ = env
    first = c.post("locations", json={"name": "Regal"}).json()["id"]
    assert c.delete(f"locations/{first}").status_code == 204
    again = c.post("locations", json={"name": "Kiste"}).json()["id"]
    # An old label for the deleted place must not open the new one.
    assert again > first
    brand = c.post("brands", json={"name": "A", "tare": 200}).json()["id"]
    assert c.delete(f"brands/{brand}").status_code == 204
    assert c.post("brands", json={"name": "B", "tare": 200}).json()["id"] > brand
    c.post("brands", json={"name": "C", "tare": 200})
    body = {"name": "Basic", "brand_id": 3, "material": "PLA", "colors": ["#FFFFFF"]}
    product = c.post("products", json=body).json()["id"]
    assert c.delete(f"products/{product}").status_code == 204
    assert c.post("products", json=body).json()["id"] > product


def test_a_restore_never_frees_an_id(env):  # noqa: F811
    c, _ = env
    name = c.post("backups").json()["name"]
    first = c.post("locations", json={"name": "Regal"}).json()["id"]
    second = c.post("locations", json={"name": "Kiste"}).json()["id"]
    assert c.delete(f"locations/{second}").status_code == 204
    brand = c.post("brands", json={"name": "A", "tare": 200}).json()["id"]
    data = c.get("backups/" + name).content
    headers = {"Content-Type": "application/octet-stream"}
    # Restoring twice: the second one finds the tables empty.
    for _ in range(2):
        assert c.post("restore", content=data, headers=headers).status_code == 200
        c.post("login", json=admin)
    assert c.get("locations").json() == []
    # Labels printed for places the backup does not know must stay dead.
    assert c.post("locations", json={"name": "Neu"}).json()["id"] > second > first
    assert c.post("brands", json={"name": "B", "tare": 200}).json()["id"] > brand
