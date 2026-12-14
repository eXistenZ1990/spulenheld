import io
import ssl
import sys
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app import consumption, reports
from app import models as m
from app.db import Base, database
from app.main import app

sys.path.insert(0, str(Path(__file__).parents[2] / "simulator"))
import ftps

admin = {"username": "admin", "password": "testing-only-123"}


def threemf(*plates):
    """plates: (index, [(type, color, grams), ...]) per plate."""
    xml = "<config>"
    for index, items in plates:
        xml += f'<plate><metadata key="index" value="{index}"/>'
        for n, (kind, color, grams) in enumerate(items, 1):
            xml += (
                f'<filament id="{n}" type="{kind}" color="{color}" used_g="{grams}"/>'
            )
        xml += "</plate>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(consumption.METADATA, xml + "</config>")
    buf.seek(0)
    return buf


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "c" * 40)
    monkeypatch.setenv("PRINTER_WORKERS", "0")
    monkeypatch.setenv("BACKUP_HOURS", "0")
    monkeypatch.setenv("NOTIFY_SECONDS", "0")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    engine = create_engine(f"sqlite:///{tmp_path / 'jobs.db'}")

    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    monkeypatch.setattr(consumption, "engine", engine)
    with Session(engine) as db:
        p = m.Printer(
            name="X1",
            serial="S1",
            host="printer",
            model="X1C",
            extruders=1,
            status="online",
            firmware="",
            certificate=b"pinned",
        )
        p.set_code("code-123")
        brand = m.Brand(name="B", website="", tare=200)
        db.add_all([p, brand])
        db.flush()
        spools = []
        for color in ("#FF0000", "#0000FF"):
            product = m.Product(
                brand_id=brand.id,
                name="Basic",
                material="PLA",
                variant="",
                color_name="",
                colors=[color],
                diameter=1.75,
                density=1.24,
                price=None,
                notes="",
                image_url="",
            )
            db.add(product)
            db.flush()
            spool = m.Spool(
                product_id=product.id,
                initial=1000,
                tare=200,
                remaining=500,
                supplier="",
                batch="",
                status="active",
                notes="",
            )
            db.add(spool)
            spools.append(spool)
        db.commit()
        trays = [
            {"id": "0", "tray_type": "PLA", "tray_color": "FF0000FF"},
            {"id": "1", "tray_type": "PLA", "tray_color": "0000FFFF"},
        ]
        reports.apply_report(
            db, p, {"print": {"ams": {"ams": [{"id": "0", "tray": trays}]}}}
        )
        slots = db.scalars(select(m.Slot).order_by(m.Slot.slot_index))
        for spool, slot in zip(spools, slots, strict=True):
            reports.attach(db, spool, slot)
        db.commit()
        yield engine, db, p, [s.id for s in spools]
    engine.dispose()


def report(state, now="0", percent=None, **extra):
    data = {
        "gcode_state": state,
        "subtask_name": "Benchy",
        "gcode_file": "/data/Metadata/plate_2.gcode",
        "ams": {"tray_now": now},
        **extra,
    }
    if percent is not None:
        data["mc_percent"] = percent
    return {"print": data}


def remaining(engine, sid):
    with Session(engine) as db:
        return db.get(m.Spool, sid).remaining


def job_of(engine):
    with Session(engine) as db:
        return db.scalars(select(m.Job)).one()


def test_finished_print_books_sliced_weight_from_the_printer(env):
    engine, db, p, (red, _) = env
    reports.apply_report(db, p, report("PREPARE"))
    reports.apply_report(db, p, report("RUNNING", percent=50))
    job = job_of(engine)
    assert job.state == "running" and job.progress == 50
    assert job.seen == [{"slot_id": 1, "spool_id": red}]
    reports.apply_report(db, p, report("FINISH"))
    assert job_of(engine).booking == "pending"

    calls = []

    def fetch(target, paths):
        calls.append((target, paths))
        return threemf((1, [("PLA", "#00FF00", 99)]), (2, [("PLA", "#FF0000", 12.5)]))

    consumption.book(job.id, fetch)
    target, paths = calls[0]
    assert target.code == "code-123" and target.certificate == b"pinned"
    assert "/cache/Benchy.gcode.3mf" in paths
    assert remaining(engine, red) == 487.5
    job = job_of(engine)
    assert job.booking == "booked" and job.usage[0]["grams"] == 12.5
    with Session(engine) as s:
        printed = s.scalars(select(m.Event).filter_by(kind="printed")).one()
        assert printed.source == "auto_print" and printed.data["job_id"] == job.id
    consumption.book(job.id, fetch)
    assert remaining(engine, red) == 487.5


def test_failed_print_books_the_printed_share(env):
    engine, db, p, (red, _) = env
    reports.apply_report(db, p, report("RUNNING", percent=40))
    reports.apply_report(db, p, report("FAILED"))
    sliced = threemf((2, [("PLA", "#FF0000", 50)]))
    consumption.book(job_of(engine).id, lambda t, paths: sliced)
    assert remaining(engine, red) == 480
    assert job_of(engine).state == "failed"


def test_multi_material_prints_match_type_and_color(env):
    engine, db, p, (red, blue) = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("RUNNING", now="1"))
    reports.apply_report(db, p, report("FINISH"))
    sliced = threemf((2, [("PLA", "#0000EE", 7), ("PLA", "#EE0000", 3)]))
    consumption.book(job_of(engine).id, lambda t, paths: sliced)
    assert remaining(engine, red) == 497
    assert remaining(engine, blue) == 493


def test_missing_slicing_data_leaves_the_job_for_review(env):
    engine, db, p, (red, _) = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))

    def fail(target, paths):
        raise FileNotFoundError

    consumption.book(job_of(engine).id, fail)
    job = job_of(engine)
    assert job.booking == "review"
    assert job.usage == [{"slot_id": 1, "spool_id": red, "grams": None}]
    assert remaining(engine, red) == 500


def test_new_task_closes_a_stale_job(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING", task_id="11"))
    reports.apply_report(db, p, report("RUNNING", task_id="12"))
    with Session(engine) as s:
        states = [j.state for j in s.scalars(select(m.Job).order_by(m.Job.id))]
    assert states == ["failed", "running"]


def test_reports_without_state_keep_the_job(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, {"print": {"mc_percent": 70}})
    job = job_of(engine)
    assert job.progress == 70 and job.state == "running"


def test_correction_applies_only_the_difference(env):
    engine, db, p, (red, blue) = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))
    sliced = threemf((2, [("PLA", "#FF0000", 20)]))
    consumption.book(job_of(engine).id, lambda t, paths: sliced)

    def override():
        with Session(engine, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[database] = override
    try:
        with TestClient(app, base_url="http://testserver/api/v1/") as c:
            assert c.post("setup", json=admin).status_code == 200
            job = c.get("jobs").json()[0]
            assert job["grams"] == 20 and job["booking"] == "booked"
            usage = [{"spool_id": red, "grams": 15}, {"spool_id": blue, "grams": 4}]
            assert c.put(f"jobs/{job['id']}", json={"usage": usage}).status_code == 200
            assert c.put("jobs/99", json={"usage": []}).status_code == 404
            bad = {"usage": [{"spool_id": red, "grams": -1}]}
            assert c.put(f"jobs/{job['id']}", json=bad).status_code == 422
    finally:
        app.dependency_overrides.clear()
    assert remaining(engine, red) == 485
    assert remaining(engine, blue) == 496


def test_slicing_metadata_parsing():
    found = consumption.filaments(threemf((1, [("PETG", "#00AA00FF", 3.21)])), None)
    assert found == [{"type": "PETG", "color": "#00AA00", "grams": 3.21}]
    two = threemf((1, [("PLA", "#000000", 1)]), (2, [("ABS", "#FFFFFF", 2)]))
    assert consumption.filaments(two, 2)[0]["type"] == "ABS"
    with pytest.raises(ValueError):
        consumption.filaments(threemf((1, []), (2, [])), 3)
    assert consumption.plate_of("/data/Metadata/plate_3.gcode") == 3
    paths = consumption.candidates("../../etc/x.3mf", "Benchy\r\nDELE /x")
    assert all(".." not in p and "\n" not in p for p in paths)
    assert consumption.candidates("model.gcode.3mf", "model")[0] == "/model.gcode.3mf"


@pytest.fixture
def ftps_server(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "printer")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .issuer_name(name)
        .subject_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    (tmp_path / "c.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "k.pem").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    root = tmp_path / "sd"
    (root / "cache").mkdir(parents=True)
    sliced = threemf((1, [("PLA", "#FF0000", 4)])).read()
    (root / "cache" / "Benchy.gcode.3mf").write_bytes(sliced)
    server = ftps.Server(
        ("127.0.0.1", 0), root, "code-123", tmp_path / "c.pem", tmp_path / "k.pem"
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server, cert.public_bytes(serialization.Encoding.DER)
    server.shutdown()
    server.server_close()


def test_ftps_download_reads_the_file_over_pinned_tls(ftps_server):
    server, der = ftps_server
    port = server.server_address[1]
    target = consumption.Target("127.0.0.1", "code-123", der, True, port)
    with consumption.download(target, ["/missing.3mf", "/cache/Benchy.gcode.3mf"]) as f:
        assert consumption.filaments(f, None)[0]["grams"] == 4
    with pytest.raises(FileNotFoundError):
        consumption.download(target, ["/../c.pem", "/nothing.3mf"])
    with pytest.raises(ssl.SSLError):
        other = consumption.Target("127.0.0.1", "code-123", b"other", True, port)
        consumption.download(other, [])
    unpinned = consumption.Target("127.0.0.1", "code-123", None, False, port)
    consumption.download(unpinned, ["/cache/Benchy.gcode.3mf"]).close()


def test_unreadable_or_empty_slicing_data_needs_review(env):
    engine, db, p, (red, _) = env
    with pytest.raises(ValueError):
        consumption.filaments(threemf((1, [("PLA", "#FF0000", 0)])), None)
    with pytest.raises(ValueError):
        consumption.filaments(threemf((1, [("PLA", "#FF0000", "n/a")])), None)
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))
    empty = threemf((2, [("PLA", "#FF0000", 0)]))
    consumption.book(job_of(engine).id, lambda t, paths: empty)
    assert job_of(engine).booking == "review"
    assert remaining(engine, red) == 500


def test_a_broken_booking_goes_to_review_instead_of_retrying(env, monkeypatch):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))
    monkeypatch.setenv("SECRET_KEY", "d" * 40)
    consumption.book(job_of(engine).id, lambda t, paths: threemf())
    job = job_of(engine)
    assert job.booking == "review"
    assert job.usage == [
        {"slot_id": 1, "spool_id": job.seen[0]["spool_id"], "grams": None}
    ]
