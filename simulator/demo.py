import io, json, sys, threading, time, zipfile
from pathlib import Path
import paho.mqtt.client as mqtt

path = Path("/tmp/slots.json")
job = Path("/tmp/print.json")
storage = Path("/tmp/sdcard")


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


def write(target, data):
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(target)


def sliced(material, color, grams):
    """A minimal sliced project with the metadata Spulenheld reads."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "Metadata/slice_info.config",
            '<config><plate><metadata key="index" value="1"/>'
            f'<filament id="1" type="{material}" color="#{color[:6]}" used_g="{grams}"/>'
            "</plate></config>",
        )
    return buf.getvalue()


if len(sys.argv) > 1 and sys.argv[1] == "print":
    # print <slot> <grams> | print progress <percent> | print finish | print fail
    state = json.loads(job.read_text()) if job.exists() else {}
    action = sys.argv[2]
    if action in ("finish", "fail"):
        state["state"] = "FINISH" if action == "finish" else "FAILED"
    elif action == "progress":
        state["percent"] = max(0, min(100, int(sys.argv[3])))
    else:
        idx = int(action) - 1
        tray = json.loads(path.read_text())[idx]
        assert 0 <= idx < 4 and len(tray) > 1, "slot must hold a spool"
        name = f"Demo-{int(time.time())}"
        (storage / "cache").mkdir(parents=True, exist_ok=True)
        (storage / "cache" / f"{name}.gcode.3mf").write_bytes(
            sliced(tray["tray_type"], tray["tray_color"], float(sys.argv[3]))
        )
        state = {"state": "RUNNING", "name": name, "slot": idx, "percent": 0, "task": name}
    write(job, state)
    sys.exit()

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
    write(path, slots)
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
            "gcode_state": "IDLE",
        }
    }
    if job.exists():
        state = json.loads(job.read_text())
        report["print"].update(
            gcode_state=state["state"],
            subtask_name=state["name"],
            subtask_id=state["task"],
            gcode_file=state["name"] + ".gcode.3mf",
            mc_percent=state["percent"],
        )
        if state["state"] == "RUNNING":
            report["print"]["ams"]["tray_now"] = str(state["slot"])
    client.publish("device/DEMO001/report", json.dumps(report))


def connect(c, u, f, reason, properties):
    c.subscribe("device/DEMO001/request")


def message(c, u, msg):
    if json.loads(msg.payload).get("pushing", {}).get("command") == "pushall":
        publish()


from ftps import Server

storage.mkdir(exist_ok=True)
ftp = Server(("0.0.0.0", 990), storage, "demo-only", "/certs/server.crt", "/certs/server.key")
threading.Thread(target=ftp.serve_forever, daemon=True).start()

client.on_connect = connect
client.on_message = message
ready = Path("/tmp/mqtt-ready")
ready.unlink(missing_ok=True)
client.connect_async("broker", 8883)
client.loop_start()
last = ""
while True:
    state = path.read_text() + (job.read_text() if job.exists() else "")
    if not client.is_connected():
        ready.unlink(missing_ok=True)
        last = ""
    elif state != last:
        publish()
        last = state
        ready.touch()
    time.sleep(0.25)
