import json, sys, time
from pathlib import Path
import paho.mqtt.client as mqtt

path = Path("/tmp/slots.json")


def tray(i, mode):
    if mode == "empty":
        return {"id": str(i)}
    t = {
        "id": str(i),
        "tray_type": "PLA",
        "tray_color": "00796BFF",
        "tray_uuid": "0" * 32,
        "remain": -1,
        "tray_weight": "1000",
    }
    if mode in ("rfid", "new"):
        t.update(
            tray_uuid=("A" if mode == "rfid" else "B") * 32,
            tag_uid=("C" if mode == "rfid" else "D") * 16,
            remain=62,
            tray_color="F57945FF",
            tray_info_idx="GFA00",
            tray_sub_brands="PLA Basic",
        )
    return t


if len(sys.argv) > 1:
    slots = json.loads(path.read_text())
    idx = int(sys.argv[1]) - 1
    mode = sys.argv[2]
    assert 0 <= idx < 4 and mode in ("empty", "rfid", "foreign", "new")
    if mode in ("rfid", "new"):
        for n, item in enumerate(slots):
            if item.get("tray_uuid") == tray(idx, mode)["tray_uuid"]:
                slots[n] = tray(n, "empty")
    slots[idx] = tray(idx, mode)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(slots))
    temp.replace(path)
    sys.exit()

from sqlalchemy.orm import Session
from app.db import engine
from app import models as m, schemas as s
from app.key import ensure_key

ensure_key()
with Session(engine) as db:
    if (
        not db.query(m.Printer).count()
        and not db.query(m.User).count()
        and not db.query(m.Brand).count()
    ):
        p = m.Printer(
            name="Spulenheld Demo",
            model="P1S",
            serial="DEMO001",
            host="broker",
            status="offline",
            firmware="demo",
            extruders=1,
            use_remain=True,
        )
        p.set_code("demo-only")
        b = m.Brand(name="Demo", website="", tare=200)
        db.add_all([p, b, m.Location(name="Box A", description="", humidity_note="")])
        db.flush()
        for color, uuid in [("#F57945", "A" * 32), ("#00796B", None)]:
            product = m.Product(
                **s.Product(
                    brand_id=b.id, name="Basic", material="PLA", colors=[color]
                ).model_dump()
            )
            db.add(product)
            db.flush()
            db.add(
                m.Spool(
                    **s.Spool(
                        product_id=product.id,
                        initial=1000,
                        remaining=1000,
                        tare=200,
                        tray_uuid=uuid,
                    ).model_dump()
                )
            )
        db.commit()

if not path.exists():
    path.write_text(
        json.dumps(
            [
                tray(i, mode)
                for i, mode in enumerate(["rfid", "foreign", "empty", "empty"])
            ]
        )
    )
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.username_pw_set("bblp", "demo-only")
client.tls_set("/certs/server.crt")


def publish():
    slots = json.loads(path.read_text())
    report = {
        "print": {
            "ams": {
                "ams": [{"id": "0", "humidity": "3", "temp": "24.5", "tray": slots}],
                "tray_now": "0" if len(slots[0]) > 1 else "255",
            },
            "vt_tray": {"id": "254"},
        }
    }
    client.publish("device/DEMO001/report", json.dumps(report))


def connect(c, u, f, reason, properties):
    c.subscribe("device/DEMO001/request")


def message(c, u, msg):
    if json.loads(msg.payload).get("pushing", {}).get("command") == "pushall":
        publish()


client.on_connect = connect
client.on_message = message
client.connect_async("broker", 8883)
client.loop_start()
last = ""
while True:
    state = path.read_text()
    if state != last and client.is_connected():
        publish()
        last = state
    time.sleep(0.25)
