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
    monkeypatch.setenv("DRYING_SECONDS", "0")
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


def status(engine, sid):
    with Session(engine) as db:
        return db.get(m.Spool, sid).status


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


def test_ftps_data_connections_are_pinned_too(ftps_server, monkeypatch):
    server, der = ftps_server
    seen = []
    original = consumption.ImplicitFTPS.__init__

    def spy(self, context, pin):
        original(self, context, lambda cert: (seen.append(cert), pin(cert)))

    monkeypatch.setattr(consumption.ImplicitFTPS, "__init__", spy)
    target = consumption.Target(
        "127.0.0.1", "code-123", der, True, server.server_address[1]
    )
    consumption.download(target, ["/cache/Benchy.gcode.3mf"]).close()
    # The control connection and the data connection of the download.
    assert seen == [der, der]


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


# Filament check at print start


def set_remaining(engine, sid, grams):
    with Session(engine) as s:
        s.get(m.Spool, sid).remaining = grams
        s.commit()


def start(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING"))
    return job_of(engine).id


def sliced(*items):
    return lambda target, paths: threemf((2, list(items)))


def test_print_start_check_passes_when_the_spool_has_enough(env):
    engine, _, _, (red, _) = env
    job = start(env)
    consumption.check(job, sliced(("PLA", "#FF0000", 100)))
    check = job_of(engine).check
    assert check["status"] == "ok"
    assert check["items"] == [
        {
            "slot_id": 1,
            "spool_id": red,
            "material": "PLA",
            "color": "#FF0000",
            "planned": 100,
            "needed": 110,
            "remaining": 500,
            "state": "ok",
            "backup": [],
        }
    ]


@pytest.mark.parametrize(
    ("planned", "remaining", "state"),
    [
        (100, 110, "ok"),  # 10 % reserve, exactly on the limit
        (100, 109.9, "short"),
        (50, 60, "ok"),  # the 10 g reserve is larger than 10 %
        (50, 59, "short"),
    ],
)
def test_the_reserve_uses_the_larger_of_percent_and_grams(
    env, planned, remaining, state
):
    engine, _, _, (red, _) = env
    set_remaining(engine, red, remaining)
    job = start(env)
    consumption.check(job, sliced(("PLA", "#FF0000", planned)))
    assert job_of(engine).check["status"] == state


def test_reserve_comes_from_the_limits(env):
    engine, _, _, (red, _) = env
    with Session(engine) as s:
        s.add(
            m.Limits(
                id=1, grams=100, humidity=4, days=30, reserve_pct=0, reserve_grams=0
            )
        )
        s.commit()
    set_remaining(engine, red, 100)
    consumption.check(start(env), sliced(("PLA", "#FF0000", 100)))
    assert job_of(engine).check["status"] == "ok"


def add_spare(env, color="FF0000FF"):
    """A third tray with another spool of the red filament."""
    engine, db, p, (red, _) = env
    tray = {"id": "2", "tray_type": "PLA", "tray_color": color}
    reports.apply_report(
        db, p, {"print": {"ams": {"ams": [{"id": "0", "tray": [tray]}]}}}
    )
    with Session(engine) as s:
        product = s.get(m.Spool, red).product_id
        spare = m.Spool(
            product_id=product,
            initial=1000,
            tare=200,
            remaining=300,
            supplier="",
            batch="",
            status="active",
            notes="",
        )
        s.add(spare)
        s.flush()
        slot = s.scalars(select(m.Slot).filter_by(slot_index=2)).one()
        reports.attach(s, spare, slot)
        s.commit()
        return spare.id


def test_an_identical_spool_in_another_slot_is_a_backup(env):
    engine, _, _, (red, _) = env
    spare = add_spare(env)
    set_remaining(engine, red, 50)
    consumption.check(start(env), sliced(("PLA", "#FF0000", 100)))
    check = job_of(engine).check
    assert check["status"] == "backup"
    assert check["items"][0]["spool_id"] == red
    assert check["items"][0]["backup"] == [spare]


def test_other_filaments_are_no_backup(env):
    engine, _, _, (red, _) = env
    set_remaining(engine, red, 50)
    consumption.check(start(env), sliced(("PLA", "#FF0000", 100)))
    check = job_of(engine).check
    assert check["status"] == "short"
    assert check["items"][0]["backup"] == []


def test_unreadable_files_are_retried_once_then_unknown(env):
    engine, *_ = env
    calls, pauses = [], []

    def fail(target, paths):
        calls.append(paths)
        raise FileNotFoundError

    consumption.check(start(env), fail, pause=pauses.append)
    assert len(calls) == 2 and pauses == [consumption.RETRY_SECONDS]
    assert job_of(engine).check == {"status": "unknown", "reason": "file", "items": []}


def test_a_late_file_is_found_on_the_retry(env):
    engine, *_ = env
    attempts = []

    def late(target, paths):
        attempts.append(1)
        if len(attempts) == 1:
            raise FileNotFoundError
        return threemf((2, [("PLA", "#FF0000", 10)]))

    consumption.check(start(env), late, pause=lambda s: None)
    assert job_of(engine).check["status"] == "ok"


def test_filaments_without_a_matching_spool_are_unknown(env):
    engine, *_ = env
    consumption.check(start(env), sliced(("ABS", "#000000", 10)))
    check = job_of(engine).check
    assert check["status"] == "unknown" and check["reason"] == "slot"
    assert check["items"][0]["state"] == "unknown"


def test_short_wins_over_unknown_and_backup(env):
    engine, _, _, (red, _) = env
    set_remaining(engine, red, 5)
    sliced_two = sliced(("PLA", "#FF0000", 100), ("ABS", "#000000", 10))
    consumption.check(start(env), sliced_two)
    check = job_of(engine).check
    assert check["status"] == "short"
    assert [i["state"] for i in check["items"]] == ["short", "unknown"]


def test_a_result_for_a_finished_job_is_discarded(env):
    engine, db, p, _ = env
    job = start(env)

    def finish_meanwhile(target, paths):
        reports.apply_report(db, p, report("FINISH"))
        return threemf((2, [("PLA", "#FF0000", 10)]))

    consumption.check(job, finish_meanwhile)
    assert job_of(engine).check is None


def test_a_job_is_checked_only_once(env):
    engine, *_ = env
    job = start(env)
    entered, release = threading.Event(), threading.Event()
    calls = []

    def slow(target, paths):
        calls.append(1)
        entered.set()
        release.wait(5)
        return threemf((2, [("PLA", "#FF0000", 10)]))

    worker = threading.Thread(target=consumption.check, args=(job, slow))
    worker.start()
    assert entered.wait(5)
    consumption.check(job, slow)  # a second report while the first check runs
    release.set()
    worker.join(5)
    consumption.check(job, slow)  # already checked
    assert len(calls) == 1 and job_of(engine).check["status"] == "ok"


def test_check_pending_starts_only_for_local_printers_with_files(env, monkeypatch):
    engine, _, p, _ = env
    job = start(env)
    monkeypatch.setattr(consumption, "check", lambda job_id: None)
    assert consumption.check_pending(p.id) == [job]
    for change in ({"files": False}, {"connection": "cloud"}):
        with Session(engine) as s:
            printer = s.get(m.Printer, p.id)
            printer.files, printer.connection = True, "local"
            for key, value in change.items():
                setattr(printer, key, value)
            s.commit()
        assert consumption.check_pending(p.id) == []


def test_check_pending_skips_checked_jobs(env, monkeypatch):
    _, _, p, _ = env
    consumption.check(start(env), sliced(("PLA", "#FF0000", 10)))
    monkeypatch.setattr(consumption, "check", lambda job_id: None)
    assert consumption.check_pending(p.id) == []


def test_reports_with_a_print_state_start_the_check(env, monkeypatch):
    import json

    from app import ingest

    engine, _, p, _ = env
    monkeypatch.setattr(ingest, "engine", engine)
    calls = []
    monkeypatch.setattr(consumption, "book_pending", lambda pid: None)
    monkeypatch.setattr(consumption, "check_pending", calls.append)
    ingest.receive(p.id, p.revision, json.dumps(report("RUNNING")).encode())
    assert calls == [p.id]


def test_short_prints_raise_an_alert_until_they_end(env):
    from app import notify, overview

    engine, db, p, (red, _) = env
    set_remaining(engine, red, 85)
    job = start(env)
    consumption.check(job, sliced(("PLA", "#FF0000", 120)))
    with Session(engine) as s:
        short = overview.summarize(s)["short"]
        assert short == [
            {
                "id": job,
                "name": "Benchy",
                "printer_id": p.id,
                "printer": "X1",
                "items": [job_of(engine).check["items"][0]],
            }
        ]
        text = notify.alerts(s)[f"short:{job}"]
    assert "Benchy" in text and "X1" in text and f"S-{red:04}" in text
    assert "85" in text and "132" in text
    reports.apply_report(db, p, report("FINISH"))
    with Session(engine) as s:
        assert overview.summarize(s)["short"] == []
        assert f"short:{job}" not in notify.alerts(s)


def test_backup_and_unknown_raise_no_alert(env):
    from app import notify

    engine, _, _, (red, _) = env
    add_spare(env)
    set_remaining(engine, red, 50)
    consumption.check(start(env), sliced(("PLA", "#FF0000", 100)))
    with Session(engine) as s:
        assert not [k for k in notify.alerts(s) if k.startswith("short:")]


def test_a_finished_check_wakes_the_notifications(env, monkeypatch):
    from app import notify

    woken = []
    monkeypatch.setattr(notify, "wake", lambda: woken.append(1))
    consumption.check(start(env), sliced(("PLA", "#FF0000", 10)))
    assert woken == [1]


def test_jobs_list_the_check(env):
    engine, *_ = env
    consumption.check(start(env), sliced(("PLA", "#FF0000", 10)))
    with Session(engine) as s:
        job = s.scalars(select(m.Job)).one()
        assert consumption.present(job)["check"]["status"] == "ok"


def test_a_spare_used_by_the_same_print_is_no_backup(env):
    engine, _, _, (red, _) = env
    spare = add_spare(env)
    set_remaining(engine, red, 50)
    two = sliced(("PLA", "#FF0000", 100), ("PLA", "#FF0000", 100))
    consumption.check(start(env), two)
    check = job_of(engine).check
    assert [(i["spool_id"], i["state"]) for i in check["items"]] == [
        (red, "short"),
        (spare, "ok"),
    ]
    assert check["status"] == "short"


def test_the_retry_reads_the_file_name_reported_meanwhile(env):
    engine, db, p, _ = env
    reports.apply_report(
        db, p, {"print": {"gcode_state": "PREPARE", "ams": {"tray_now": "0"}}}
    )
    job = job_of(engine).id
    seen = []

    def fetch(target, paths):
        seen.append(paths)
        if len(seen) == 1:
            raise FileNotFoundError
        return threemf((2, [("PLA", "#FF0000", 10)]))

    def pause(seconds):
        reports.apply_report(db, p, report("RUNNING"))

    consumption.check(job, fetch, pause=pause)
    assert "/cache/Benchy.gcode.3mf" in seen[1]
    assert job_of(engine).check["status"] == "ok"


def test_check_pending_waits_for_a_file_name(env, monkeypatch):
    _, db, p, _ = env
    reports.apply_report(db, p, {"print": {"gcode_state": "PREPARE"}})
    monkeypatch.setattr(consumption, "check", lambda job_id: None)
    assert consumption.check_pending(p.id) == []
    reports.apply_report(db, p, report("RUNNING"))
    assert len(consumption.check_pending(p.id)) == 1


def test_check_pending_skips_a_check_in_progress(env, monkeypatch):
    _, _, p, _ = env
    job = start(env)
    monkeypatch.setattr(consumption, "check", lambda job_id: None)
    consumption.checking.add(job)
    try:
        assert consumption.check_pending(p.id) == []
    finally:
        consumption.checking.discard(job)


def test_a_deleted_spool_does_not_block_other_alerts(env):
    from app import notify

    engine, _, _, (red, blue) = env
    set_remaining(engine, red, 5)
    job = start(env)
    consumption.check(job, sliced(("PLA", "#FF0000", 100)))
    set_remaining(engine, blue, 20)  # low: another alert must still come
    with Session(engine) as s:
        s.execute(m.Event.__table__.delete())
        spool = s.get(m.Spool, red)
        spool.slot_id = None
        s.flush()
        s.delete(spool)
        s.commit()
        current = notify.alerts(s)
    assert f"low:{blue}" in current
    assert f"#{red}" in current[f"short:{job}"]


def test_the_active_slot_wins_among_identical_filaments(env):
    engine, db, p, _ = env
    spare = add_spare(env)
    reports.apply_report(db, p, report("RUNNING", now="2"))
    job = job_of(engine)
    assert {"slot_id": 3, "spool_id": spare} in job.seen
    consumption.check(job.id, sliced(("PLA", "#FF0000", 100)))
    assert job_of(engine).check["items"][0]["spool_id"] == spare


def add_unknown_tray(env, color="00FF00FF"):
    """A third tray Spulenheld has no spool for."""
    _, db, p, _ = env
    tray = {"id": "2", "tray_type": "PLA", "tray_color": color}
    reports.apply_report(
        db, p, {"print": {"ams": {"ams": [{"id": "0", "tray": [tray]}]}}}
    )


def test_the_color_wins_over_a_known_spool(env):
    engine, db, p, (red, _) = env
    add_unknown_tray(env)
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("RUNNING", now="2"))
    reports.apply_report(db, p, report("FINISH"))
    sliced = threemf((2, [("PLA", "#00EE00", 5), ("PLA", "#EE0000", 3)]))
    consumption.book(job_of(engine).id, lambda t, paths: sliced)
    job = job_of(engine)
    assert remaining(engine, red) == 497
    assert job.booking == "review"
    assert [(u["slot_id"], u["spool_id"], u["grams"]) for u in job.usage] == [
        (3, None, 5),
        (1, red, 3),
    ]


def test_auto_refill_books_the_spools_in_the_order_they_ran(env):
    engine, db, p, (red, _) = env
    spare = add_spare(env)
    set_remaining(engine, red, 10)
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("RUNNING", now="2"))
    reports.apply_report(db, p, report("FINISH"))
    consumption.book(job_of(engine).id, sliced(("PLA", "#FF0000", 50)))
    job = job_of(engine)
    assert remaining(engine, red) == 0
    assert remaining(engine, spare) == 260
    assert job.booking == "booked"
    assert [(u["spool_id"], u["grams"]) for u in job.usage] == [(red, 10), (spare, 40)]


def test_a_print_cancelled_at_zero_percent_books_nothing(env):
    engine, db, p, (red, _) = env
    reports.apply_report(db, p, report("RUNNING", percent=0))
    reports.apply_report(db, p, report("FAILED"))

    def fail(target, paths):
        raise AssertionError("nothing to read")

    consumption.book(job_of(engine).id, fail)
    job = job_of(engine)
    assert job.booking == "booked"
    assert job.usage == [{"slot_id": 1, "spool_id": red, "grams": 0}]
    assert remaining(engine, red) == 500


def test_several_plates_without_a_plate_name_need_review():
    two = threemf((1, [("PLA", "#000000", 1)]), (2, [("ABS", "#FFFFFF", 2)]))
    with pytest.raises(ValueError):
        consumption.filaments(two, None)


def test_the_ams_estimate_is_not_booked_twice(env):
    engine, db, p, (red, _) = env
    uuid = "A" * 32
    with Session(engine) as s:
        s.get(m.Spool, red).tray_uuid = uuid
        s.get(m.Printer, p.id).use_remain = True
        s.commit()
    db.refresh(p)

    def tray(remain):
        item = {"id": "0", "tray_type": "PLA", "tray_color": "FF0000FF"}
        return {
            "ams": {
                "ams": [
                    {"id": "0", "tray": [dict(item, tray_uuid=uuid, remain=remain)]}
                ]
            }
        }

    reports.apply_report(db, p, {"print": tray(50)})
    assert remaining(engine, red) == 500
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, {"print": tray(48)})
    reports.apply_report(db, p, report("FINISH"))
    consumption.book(job_of(engine).id, sliced(("PLA", "#FF0000", 20)))
    job = job_of(engine)
    assert remaining(engine, red) == 480
    assert job.booking == "booked" and job.usage[0]["grams"] == 20


def test_a_correction_returns_only_what_was_taken(env):
    engine, db, p, (red, _) = env
    set_remaining(engine, red, 10)
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))
    consumption.book(job_of(engine).id, sliced(("PLA", "#FF0000", 20)))
    assert remaining(engine, red) == 0
    assert status(engine, red) == "empty"

    def override():
        with Session(engine, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[database] = override
    try:
        with TestClient(app, base_url="http://testserver/api/v1/") as c:
            assert c.post("setup", json=admin).status_code == 200
            job = job_of(engine).id
            usage = [{"spool_id": red, "grams": 15}]
            assert c.put(f"jobs/{job}", json={"usage": usage}).status_code == 200
            assert remaining(engine, red) == 0
            usage = [{"spool_id": red, "grams": 5}]
            assert c.put(f"jobs/{job}", json={"usage": usage}).status_code == 200
            assert remaining(engine, red) == 5
            assert status(engine, red) == "active"
            assert c.put(f"jobs/{job}", json={"usage": []}).status_code == 200
            assert remaining(engine, red) == 10
            assert job_of(engine).usage == []
    finally:
        app.dependency_overrides.clear()


def test_a_new_file_closes_a_job_without_task_id(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING", percent=99))
    reports.apply_report(
        db, p, report("RUNNING", percent=0, gcode_file="/data/Metadata/plate_1.gcode")
    )
    reports.apply_report(db, p, report("RUNNING", percent=99))
    reports.apply_report(db, p, report("RUNNING", percent=2))
    with Session(engine) as s:
        jobs = [
            (j.state, j.progress) for j in s.scalars(select(m.Job).order_by(m.Job.id))
        ]
    assert jobs == [("failed", 99), ("failed", 99), ("running", 2)]


def test_a_file_reported_during_preparation_keeps_the_job(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("PREPARE", percent=0, gcode_file="Benchy.3mf"))
    reports.apply_report(db, p, report("RUNNING", percent=1))
    with Session(engine) as s:
        assert s.query(m.Job).count() == 1


def test_a_stale_full_progress_does_not_end_the_next_print(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING", percent=60))
    reports.apply_report(db, p, report("FINISH", percent=100))
    reports.apply_report(db, p, report("PREPARE", percent=100))
    reports.apply_report(db, p, report("RUNNING", percent=0))
    with Session(engine) as s:
        jobs = [
            (j.state, j.progress) for j in s.scalars(select(m.Job).order_by(m.Job.id))
        ]
    assert jobs == [("finished", 100), ("running", 0)]


def test_jobs_waiting_for_review_are_listed_and_on_the_overview(env):
    engine, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING"))
    reports.apply_report(db, p, report("FINISH"))

    def fail(target, paths):
        raise FileNotFoundError

    consumption.book(job_of(engine).id, fail)

    def override():
        with Session(engine, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[database] = override
    try:
        with TestClient(app, base_url="http://testserver/api/v1/") as c:
            assert c.post("setup", json=admin).status_code == 200
            waiting = c.get(f"jobs?printer_id={p.id}&booking=review").json()
            assert [j["booking"] for j in waiting] == ["review"]
            assert c.get("jobs?booking=booked").json() == []
            review = c.get("overview").json()["review"]
            assert review == [
                {
                    "id": waiting[0]["id"],
                    "name": "Benchy",
                    "printer_id": p.id,
                    "printer": "X1",
                }
            ]
    finally:
        app.dependency_overrides.clear()


def test_a_spool_marked_empty_by_hand_stays_empty_when_used(env):
    engine, _, _, (red, _) = env
    with Session(engine) as s:
        s.get(m.Spool, red).status = "empty"
        s.commit()
    with Session(engine) as s:
        spool = s.get(m.Spool, red)
        consumption.consume(spool, 10)
        assert spool.status == "empty"
        consumption.consume(spool, -5)  # a correction returning filament
        assert spool.status == "active"


def test_telemetry_does_not_refresh_the_inventory(env):
    _, db, p, _ = env
    reports.apply_report(db, p, report("RUNNING", percent=1))
    stock, version = reports.stock, reports.version
    # Progress, the active slot and AMS climate are printer state only.
    reports.apply_report(db, p, report("RUNNING", percent=2, now="1"))
    climate = {"print": {"ams": {"ams": [{"id": "0", "humidity": "2", "temp": "30"}]}}}
    reports.apply_report(db, p, climate)
    assert reports.version == version + 2 and reports.stock == stock
    # Ending the print changes what the overview lists.
    reports.apply_report(db, p, report("FINISH"))
    assert reports.stock == stock + 1


def test_a_restore_always_refreshes_the_inventory():
    stock = reports.stock
    reports.changed(inventory=True)
    assert reports.stock == stock + 1


def test_the_booking_reuses_the_file_read_at_print_start(env):
    engine, db, p, (red, _) = env
    reports.apply_report(db, p, report("RUNNING"))
    reads = []

    def fetch(target, paths):
        reads.append(paths)
        return threemf((2, [("PLA", "#FF0000", 30)]))

    consumption.check(job_of(engine).id, fetch)
    reports.apply_report(db, p, report("FINISH"))
    consumption.book(job_of(engine).id, fetch)
    assert len(reads) == 1  # up to 300 MB are not downloaded twice
    assert remaining(engine, red) == 470


def test_reports_check_for_work_only_when_jobs_change(env, monkeypatch):
    import json

    from app import ingest

    engine, _, p, _ = env
    monkeypatch.setattr(ingest, "engine", engine)
    monkeypatch.setattr(ingest, "checked_at", {})
    clock = [1000.0]
    monkeypatch.setattr(ingest.time, "monotonic", lambda: clock[0])
    calls = []
    monkeypatch.setattr(consumption, "book_pending", lambda pid: calls.append("book"))
    monkeypatch.setattr(consumption, "check_pending", lambda pid: calls.append("check"))

    def send(**extra):
        ingest.receive(
            p.id, p.revision, json.dumps(report("RUNNING", **extra)).encode()
        )

    send(percent=1)  # opens the job
    send(percent=2)  # progress only
    send(percent=3)
    assert calls == ["book", "check"]
    clock[0] += ingest.WORK_SECONDS  # pending work from before a restart is found later
    send(percent=4)
    assert calls == ["book", "check"] * 2


def test_printer_settings_refresh_the_inventory_but_status_does_not(env):
    engine, _, p, _ = env
    with Session(engine) as s:
        printer = s.get(m.Printer, p.id)
        reports.changed()  # settle the fixture's own commits first
        stock = reports.stock
        printer.status = "offline"
        s.commit()
        reports.changed()
        assert reports.stock == stock
        printer.watts = 350  # job energy costs and the overview use it
        s.commit()
        reports.changed()
        assert reports.stock == stock + 1
        assert reports.counters() == (reports.version, reports.stock)


def _tray(slot, spool, color="#FF0000"):
    return {"slot_id": slot, "spool_id": spool, "material": "PLA", "color": color}


def test_refill_starts_with_the_spool_that_ran_first_even_if_the_later_one_matched():
    # The later spool's color is a hair closer to the sliced color.
    seen = [_tray(1, 10, "#FF0000"), _tray(2, 20, "#FF0001")]
    usage, _ = consumption.allocate(
        [{"type": "PLA", "color": "#FF0001", "grams": 300}], seen, 1.0
    )
    assert usage[0]["spool_id"] == 20
    result, certain = consumption.spread(usage, seen, {10: 40, 20: 1000})
    assert certain
    assert [(u["spool_id"], u["grams"]) for u in result] == [(10, 40), (20, 260)]


def test_refill_through_a_spool_weighed_by_the_ams_needs_review():
    # Spool 10 is weighed by the AMS, so how much it fed is unknown.
    seen = [_tray(1, 10), _tray(2, 20)]
    usage = [
        {
            "slot_id": 1,
            "spool_id": 10,
            "grams": 300,
            "material": "PLA",
            "color": "#FF0000",
        }
    ]
    result, certain = consumption.spread(usage, seen, {20: 1000})
    assert not certain
    assert result == usage


def test_a_single_spool_is_not_spread():
    seen = [_tray(1, 10), _tray(2, 20, "#0000FF")]
    usage = [
        {
            "slot_id": 1,
            "spool_id": 10,
            "grams": 30,
            "material": "PLA",
            "color": "#FF0000",
        }
    ]
    assert consumption.spread(usage, seen, {10: 5, 20: 1000}) == (usage, True)
