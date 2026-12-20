"""Optional MQTT output with Home Assistant discovery. Enabled by HA_MQTT_HOST."""

import json
import logging
import os
import ssl
import threading
import time

import paho.mqtt.client as mqtt
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import costs, overview, reports
from . import models as m
from .db import engine

logger = logging.getLogger(__name__)
DEVICE = {
    "identifiers": ["spulenheld"],
    "name": "Spulenheld",
    "manufacturer": "Spulenheld",
    "model": "Filament inventory",
}
SUMMARY = {
    "count": ("Spulen|Spools", None, "spools", None),
    "grams": ("Filament gesamt|Filament total", "weight", "g", None),
    "value": ("Bestandswert|Stock value", "monetary", "EUR", None),
    "cost_today": (
        "Heute verdruckt|Printed today",
        "monetary",
        "EUR",
        "mdi:cash-minus",
    ),
    "cost_30d": (
        "Verdruckt 30 Tage|Printed in 30 days",
        "monetary",
        "EUR",
        "mdi:cash-multiple",
    ),
    "low": ("Fast leere Spulen|Spools running low", None, None, "mdi:alert"),
    "dry": ("Trocknung fällig|Drying due", None, None, "mdi:water-alert"),
    "shopping": ("Nachkaufen|To buy", None, None, "mdi:cart"),
}


def named(text: str) -> str:
    """German|English text in the language of the notifications."""
    german, english = text.split("|")
    return english if os.getenv("NOTIFY_LANGUAGE", "de") == "en" else german


def place(locations, lid):
    names: list[str] = []
    while lid is not None and len(names) < len(locations):
        loc = locations.get(lid)
        if loc is None:
            break
        names.append(loc.name)
        lid = loc.parent_id
    return " / ".join(reversed(names))


def state(db):
    """Summary values and one record per spool that is not archived."""
    data = overview.summarize(db)
    summary = {
        "count": data["count"],
        "grams": data["grams"],
        "value": data["value"],
        "low": len(data["low"]),
        "dry": len(data["dry"]),
        "shopping": sum(item["need"] for item in data["shopping"]),
        **costs.today_costs(db),
    }
    products = {p.id: p for p in db.scalars(select(m.Product))}
    locations = {loc.id: loc for loc in db.scalars(select(m.Location))}
    spools = {}
    for spool in db.scalars(select(m.Spool).where(m.Spool.status != "archived")):
        p = products[spool.product_id]
        spools[spool.id] = {
            "number": f"S-{spool.id:04}",
            "name": " ".join(x for x in (p.material, p.name, p.color_name) if x),
            "remaining": spool.remaining,
            "percent": round(100 * spool.remaining / spool.initial, 1),
            "material": p.material,
            "color": p.colors[0] if p.colors else "",
            "location": place(locations, spool.location_id)
            if spool.location_id
            else ("AMS" if spool.slot_id else ""),
            "status": spool.status,
        }
    return summary, spools


def messages(summary, spools, prefix, base):
    """All retained (topic, payload) pairs for the current state."""
    available = {"availability_topic": f"{base}/status", "device": DEVICE}
    out = []
    for key, (name, device_class, unit, icon) in SUMMARY.items():
        config = {
            "name": named(name),
            "unique_id": f"spulenheld_{key}",
            "object_id": f"spulenheld_{key}",
            "state_topic": f"{base}/summary",
            "value_template": f"{{{{ value_json.{key} }}}}",
            "state_class": "total" if device_class == "monetary" else "measurement",
            **available,
        }
        if device_class:
            config["device_class"] = device_class
        if unit:
            config["unit_of_measurement"] = unit
        if icon:
            config["icon"] = icon
        out.append((f"{prefix}/sensor/spulenheld_{key}/config", json.dumps(config)))
    out.append((f"{base}/summary", json.dumps(summary)))
    for sid, spool in spools.items():
        topic = f"{base}/spool/{sid}"
        config = {
            "name": f"{spool['number']} {spool['name']}",
            "unique_id": f"spulenheld_spool_{sid}",
            "object_id": f"spulenheld_spool_{sid}",
            "state_topic": topic,
            "value_template": "{{ value_json.remaining }}",
            "json_attributes_topic": topic,
            "device_class": "weight",
            "unit_of_measurement": "g",
            "state_class": "measurement",
            "icon": "mdi:printer-3d-nozzle",
            **available,
        }
        out.append(
            (f"{prefix}/sensor/spulenheld_spool_{sid}/config", json.dumps(config))
        )
        out.append((topic, json.dumps(spool)))
    return out


def removals(stale, prefix, base):
    """Empty retained payloads remove sensors of deleted or archived spools."""
    out = []
    for sid in sorted(stale):
        out.append((f"{prefix}/sensor/spulenheld_spool_{sid}/config", ""))
        out.append((f"{base}/spool/{sid}", ""))
    return out


REPUBLISH_SECONDS = 300


class Publisher:
    def __init__(self, client=None):
        prefix = os.getenv("HA_DISCOVERY_PREFIX") or "homeassistant"
        self.prefix = prefix.strip("/")
        self.base = (os.getenv("HA_TOPIC") or "spulenheld").strip("/")
        self.known: set[int] = set()
        self.sent: dict[str, str] = {}
        self.client = client or mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.stock = -1  # inventory counter of the last publish; -1 forces one
        self.last = 0.0

    def due(self, now: float) -> bool:
        """Publish after inventory changes, a reconnect or every five minutes.

        Printer telemetry does not change any sensor, so it triggers nothing.
        """
        return reports.stock != self.stock or now - self.last >= REPUBLISH_SECONDS

    def published_at(self, now: float) -> None:
        self.stock, self.last = reports.stock, now

    def connected(self, client, userdata, flags, reason, properties=None):
        if reason.is_failure:
            return
        self.sent = {}
        self.stock = -1  # a restarted broker lost the retained states
        client.publish(f"{self.base}/status", "online", qos=1, retain=True)
        # Retained discovery configs reveal spools published before a restart.
        client.subscribe(f"{self.prefix}/sensor/+/config")

    def message(self, client, userdata, msg):
        name = msg.topic.split("/")[-2]
        if name.startswith("spulenheld_spool_") and msg.payload:
            sid = name.removeprefix("spulenheld_spool_")
            if sid.isdigit():
                self.known.add(int(sid))

    def publish(self, summary, spools):
        stale = self.known - spools.keys()
        pairs = messages(summary, spools, self.prefix, self.base)
        pairs += removals(stale, self.prefix, self.base)
        for topic, payload in pairs:
            if self.sent.get(topic) != payload:
                self.client.publish(topic, payload, qos=1, retain=True)
                self.sent[topic] = payload
        self.known = set(spools)

    def run(self, stop: threading.Event):
        client = self.client
        client.on_connect = self.connected
        client.on_message = self.message
        user = os.getenv("HA_MQTT_USER")
        if user:
            client.username_pw_set(user, os.getenv("HA_MQTT_PASSWORD", ""))
        if os.getenv("HA_MQTT_TLS") == "1":
            client.tls_set_context(ssl.create_default_context())
        client.will_set(f"{self.base}/status", "offline", qos=1, retain=True)
        tls = os.getenv("HA_MQTT_TLS") == "1"
        port = int(os.getenv("HA_MQTT_PORT") or (8883 if tls else 1883))
        client.connect_async(os.environ["HA_MQTT_HOST"], port, keepalive=60)
        client.loop_start()
        try:
            while not stop.wait(5):
                if not client.is_connected() or not self.due(time.monotonic()):
                    continue
                self.published_at(time.monotonic())
                try:
                    with Session(engine) as db:
                        self.publish(*state(db))
                except Exception:  # noqa: BLE001 - keep publishing after a bad round
                    logger.warning("Home Assistant publish failed")
        finally:
            client.publish(f"{self.base}/status", "offline", qos=1, retain=True)
            client.disconnect()
            client.loop_stop()
