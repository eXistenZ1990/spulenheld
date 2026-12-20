import json
from types import SimpleNamespace

from test_api import client  # noqa: F401 - shared fixture

from app import homeassistant as ha
from app.db import database
from app.main import app


class FakeClient:
    def __init__(self):
        self.published = []
        self.subscribed = []

    def publish(self, topic, payload, qos=0, retain=False):
        self.published.append((topic, payload, retain))

    def subscribe(self, topic):
        self.subscribed.append(topic)


def current():
    sessions = app.dependency_overrides[database]()
    try:
        return ha.state(next(sessions))
    finally:
        sessions.close()


def fill(client):  # noqa: F811
    client.post("brands", json={"name": "B"})
    client.post(
        "products",
        json={
            "name": "Basic",
            "brand_id": 1,
            "material": "PLA",
            "colors": ["#AABBCC"],
            "color_name": "Blau",
            "minimum": 3,
            "price": 20,
        },
    )
    client.post("locations", json={"name": "Keller"})
    client.post("locations", json={"name": "Regal", "parent_id": 1})
    spool = {"product_id": 1, "initial": 1000, "tare": 200, "location_id": 2}
    client.post("spools", json={**spool, "remaining": 50})
    client.post("spools", json={**spool, "remaining": 800})
    client.post("spools", json={**spool, "remaining": 900, "status": "archived"})


def test_state_summarizes_inventory_and_spools(client):  # noqa: F811
    fill(client)
    summary, spools = current()
    assert summary == {
        "count": 2,
        "grams": 850,
        "value": 17.0,
        "low": 1,
        "dry": 0,
        "shopping": 1,
        "cost_today": 0.0,
        "cost_30d": 0.0,
    }
    assert sorted(spools) == [1, 2]
    assert spools[1] == {
        "number": "S-0001",
        "name": "PLA Basic Blau",
        "remaining": 50,
        "percent": 5.0,
        "material": "PLA",
        "color": "#AABBCC",
        "location": "Keller / Regal",
        "status": "new",
    }


def test_discovery_messages_and_cleanup(client):  # noqa: F811
    fill(client)
    fake = FakeClient()
    publisher = ha.Publisher(fake)
    publisher.connected(fake, None, None, SimpleNamespace(is_failure=False))
    assert fake.published == [("spulenheld/status", "online", True)]
    assert fake.subscribed == ["homeassistant/sensor/+/config"]

    stale = SimpleNamespace(
        topic="homeassistant/sensor/spulenheld_spool_9/config", payload=b"{}"
    )
    publisher.message(fake, None, stale)
    publisher.publish(*current())
    topics = {t: p for t, p, retain in fake.published if retain}
    config = json.loads(topics["homeassistant/sensor/spulenheld_spool_1/config"])
    assert config["state_topic"] == "spulenheld/spool/1"
    assert config["unit_of_measurement"] == "g"
    assert config["availability_topic"] == "spulenheld/status"
    assert json.loads(topics["spulenheld/spool/1"])["remaining"] == 50
    grams = json.loads(topics["homeassistant/sensor/spulenheld_grams/config"])
    assert grams["device_class"] == "weight"
    assert json.loads(topics["spulenheld/summary"])["count"] == 2
    assert topics["homeassistant/sensor/spulenheld_spool_9/config"] == ""
    assert "homeassistant/sensor/spulenheld_spool_3/config" not in topics

    before = len(fake.published)
    publisher.publish(*current())
    assert len(fake.published) == before

    client.delete("spools/1")
    publisher.publish(*current())
    removed = fake.published[before:]
    assert ("homeassistant/sensor/spulenheld_spool_1/config", "", True) in removed
    assert ("spulenheld/spool/1", "", True) in removed


def test_publishes_follow_the_inventory_and_reconnects():
    from app import reports

    fake = FakeClient()
    publisher = ha.Publisher(fake)
    assert publisher.due(0.0)
    publisher.published_at(0.0)
    reports.changed()  # printer telemetry only
    assert not publisher.due(10.0)
    reports.changed(inventory=True)
    assert publisher.due(10.0)
    publisher.published_at(10.0)
    # A broker restart loses retained states: publish again at once.
    publisher.connected(fake, None, None, SimpleNamespace(is_failure=False))
    assert publisher.due(11.0)
    publisher.published_at(11.0)
    assert publisher.due(11.0 + 301)


def test_sensor_names_follow_the_notification_language(monkeypatch):
    monkeypatch.setenv("NOTIFY_LANGUAGE", "en")
    configs = dict(ha.messages({}, {}, "homeassistant", "spulenheld"))
    count = json.loads(configs["homeassistant/sensor/spulenheld_count/config"])
    assert count["name"] == "Spools"
    monkeypatch.setenv("NOTIFY_LANGUAGE", "de")
    configs = dict(ha.messages({}, {}, "homeassistant", "spulenheld"))
    assert (
        json.loads(configs["homeassistant/sensor/spulenheld_low/config"])["name"]
        == "Fast leere Spulen"
    )
