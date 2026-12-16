import sys
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app import consumption, ingest, prusalink, reports, transport
from app import models as m
from app import prusaclient as pc
from app.db import Base

sys.path.insert(0, str(Path(__file__).parents[2] / "simulator"))
import prusalink as fake

PASSWORD = "demo-only"


@pytest.fixture
def printer_server():
    printer = fake.Printer()
    server = fake.serve(printer)
    yield printer, f"127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def env(tmp_path, monkeypatch, printer_server):
    printer, host = printer_server
    monkeypatch.setenv("SECRET_KEY", "d" * 40)
    engine = create_engine(f"sqlite:///{tmp_path / 'prusa.db'}")

    @event.listens_for(engine, "connect")
    def fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    for module in (consumption, prusalink):
        monkeypatch.setattr(module, "engine", engine)
    prusalink.live.clear()
    with Session(engine) as db:
        p = m.Printer(
            name="MK4S",
            serial="prusa-1",
            host=host,
            model="Prusa MK4S",
            extruders=1,
            status="offline",
            firmware="",
            connection="prusalink",
            login="maker",
            revision=7,
        )
        p.set_code(PASSWORD)
        brand = m.Brand(name="Prusament", website="", tare=200)
        db.add_all([p, brand])
        db.flush()
        unit = m.Ams(printer_id=p.id, kind="prusa", unit_index=0)
        product = m.Product(
            brand_id=brand.id,
            name="Galaxy Black",
            material="PLA",
            variant="",
            color_name="",
            colors=["#222222"],
            diameter=1.75,
            density=1.24,
            price=None,
            notes="",
            image_url="",
        )
        db.add_all([unit, product])
        db.flush()
        slot = m.Slot(ams_id=unit.id, slot_index=0, report={}, active=True)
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
        db.add_all([slot, spool])
        db.flush()
        reports.attach(db, spool, slot)
        db.commit()
        ids = (p.id, spool.id, slot.id)
    yield engine, printer, ids
    prusalink.live.clear()
    engine.dispose()


@pytest.fixture
def quiet(monkeypatch):
    """Book and check explicitly instead of in background threads."""
    calls = []
    monkeypatch.setattr(consumption, "book_pending", lambda pid: calls.append(pid))
    monkeypatch.setattr(consumption, "check_pending", lambda pid: [])
    return calls


def target(host, login="maker", secret=PASSWORD):
    return pc.Target(host, login, secret)


def step(env, *commands):
    """Change the fake printer, then poll it once like the worker."""
    engine, printer, (pid, _, _) = env
    for args in commands:
        printer.save(fake.command(printer.load(), args.split()))
    with Session(engine) as db:
        t = pc.target_of(db.get(m.Printer, pid))
    status, job = prusalink.poll(t)
    return prusalink.apply(pid, 7, status, job)


def jobs(engine):
    with Session(engine) as db:
        return list(db.scalars(select(m.Job).order_by(m.Job.id)))


def remaining(engine, sid):
    with Session(engine) as db:
        return db.get(m.Spool, sid).remaining


# Client


def test_digest_and_api_key_logins(printer_server):
    _printer, host = printer_server
    assert pc.get(target(host), "/api/version")["printer"] == "MK4S"
    assert pc.get(target(host, "", "demo-key"), "/api/v1/info")["name"] == "Demo MK4S"
    with pytest.raises(pc.Unauthorized):
        pc.get(target(host, secret="wrong"), "/api/version")
    with pytest.raises(pc.Unauthorized):
        pc.get(target(host, "", "wrong"), "/api/version")
    assert pc.get(target(host), "/api/v1/job") is None
    with pytest.raises(OSError):
        pc.get(target(host), "/api/v1/missing")
    assert pc.identify(target(host)) == {
        "printer": "MK4S",
        "firmware": "6.2.0",
        "name": "Demo MK4S",
        "serial": "DEMO-MK4S",
        "mmu": False,
    }


def test_the_secret_never_shows_in_the_target():
    assert "demo-only" not in repr(target("printer"))


def test_unreachable_printers_raise_os_errors():
    with pytest.raises(OSError):
        pc.get(target("127.0.0.1:9"), "/api/version")


def test_usage_reads_the_file_metadata(printer_server):
    printer, host = printer_server
    printer.save(fake.command(printer.load(), ["print", "12.5"]))
    path = printer.load()["job"]["file"]
    assert pc.usage(target(host), path) == [{"type": "PLA", "color": "", "grams": 12.5}]
    with pytest.raises(OSError):
        pc.usage(target(host), "/usb/OTHER.BGC")
    for unsafe in ("", "usb/A.BGC", "/usb/../A.BGC", "/usb/\nA"):
        with pytest.raises(ValueError):
            pc.usage(target(host), unsafe)


def test_metadata_parsing():
    assert pc.filaments(
        {"filament used [g]": "4.256", "filament_type": "PETG;PLA"}
    ) == [{"type": "PETG", "color": "", "grams": 4.26}]
    per_tool = {"filament used [g] per tool": [1.5, "2"], "filament_type": "PLA"}
    assert pc.filaments(per_tool)[0]["grams"] == 3.5
    for meta in (
        {},
        {"filament used [g]": 0},
        {"filament used [g]": "nan"},
        {"filament used [g]": True},
        {"filament used [g]": 1e9},
        {"filament used [g] per tool": [1, None]},
    ):
        with pytest.raises(ValueError):
            pc.filaments(meta)
    with pytest.raises(TypeError):
        pc.filaments(None)


def test_file_paths():
    assert pc.file_path({"path": "/usb", "name": "A.BGC"}) == "/usb/A.BGC"
    assert pc.file_path({"path": "/usb/A.BGC", "name": "A.BGC"}) == "/usb/A.BGC"
    assert pc.file_path({"name": "A.BGC"}) == "/A.BGC"
    assert pc.file_path(None) == ""


# Jobs


def test_a_finished_print_books_the_metadata_weight(env, quiet):
    engine, _printer, (_pid, spool, slot) = env
    assert step(env, "print 20")
    (job,) = jobs(engine)
    assert (job.state, job.task, job.file) == ("running", "1", "/usb/BENCHY.BGC")
    assert job.name == "Benchy.bgcode"
    assert job.seen == [{"slot_id": slot, "spool_id": spool}]
    step(env, "progress 40")
    assert jobs(engine)[0].progress == 40
    assert not step(env, "finish")
    job = jobs(engine)[0]
    assert (job.state, job.booking, job.progress) == ("finished", "pending", 100)
    assert quiet  # booking was started
    consumption.book(job.id)
    assert remaining(engine, spool) == 480
    assert jobs(engine)[0].booking == "booked"
    # The finished job stays visible on the printer: it is not opened again.
    step(env)
    assert len(jobs(engine)) == 1


def test_a_missing_job_answer_is_filled_in_later(env, quiet):
    engine, _printer, (pid, _, _) = env
    status = {"printer": {"state": "PRINTING"}, "job": {"id": 4, "progress": 1}}
    prusalink.apply(pid, 7, status, None)
    assert (jobs(engine)[0].file, jobs(engine)[0].name) == ("", reports.UNNAMED)
    job = {"id": 4, "file": {"name": "A.BGC", "path": "/usb", "display_name": "A"}}
    prusalink.apply(pid, 7, status, {**job, "id": 5})  # another job's answer
    assert jobs(engine)[0].file == ""
    prusalink.apply(pid, 7, status, job)
    assert (jobs(engine)[0].file, jobs(engine)[0].name) == ("/usb/A.BGC", "A")


def test_a_stopped_print_books_its_share(env, quiet):
    engine, _printer, (_pid, spool, _) = env
    step(env, "print 50", "progress 30")
    step(env, "stop")
    job = jobs(engine)[0]
    assert (job.state, job.booking, job.progress) == ("failed", "pending", 30)
    consumption.book(job.id)
    assert remaining(engine, spool) == 485


def test_an_error_ends_the_print_as_failed(env, quiet):
    engine, _printer, _ = env
    step(env, "print 50", "progress 10")
    step(env, "error")
    assert jobs(engine)[0].state == "failed"


def test_a_print_that_vanished_goes_to_review(env, quiet):
    engine, _printer, (_pid, spool, slot) = env
    step(env, "print 50")
    step(env, "vanish")
    job = jobs(engine)[0]
    assert (job.state, job.booking) == ("failed", "review")
    assert job.usage == [{"slot_id": slot, "spool_id": spool, "grams": None}]
    assert remaining(engine, spool) == 500


def test_a_new_job_id_closes_the_old_job_for_review(env, quiet):
    engine, _printer, _ = env
    step(env, "print 5")
    step(env, "print 6")
    first, second = jobs(engine)
    assert (first.state, first.booking) == ("failed", "review")
    assert (second.state, second.task) == ("running", "2")


def test_a_restart_finds_the_running_job(env, quiet):
    engine, _printer, _ = env
    step(env, "print 5")
    prusalink.live.clear()  # a restart forgets the live view, not the job
    step(env, "progress 50")
    assert len(jobs(engine)) == 1 and jobs(engine)[0].progress == 50


def test_a_lost_print_is_not_opened_again(env, quiet):
    engine, _printer, (pid, _, _) = env
    step(env, "print 5")
    prusalink.offline(pid, 7, "offline", lost=True)
    assert jobs(engine)[0].booking == "review"
    step(env, "progress 70")
    assert len(jobs(engine)) == 1


def test_offline_keeps_a_running_job_until_lost(env, quiet):
    engine, _printer, (pid, _, _) = env
    step(env, "print 5")
    prusalink.offline(pid, 7, "offline")
    assert jobs(engine)[0].state == "running"
    assert pid not in prusalink.live


def test_a_spool_loaded_mid_print_replaces_the_empty_slot(env, quiet):
    engine, _printer, (_pid, spool, slot) = env
    with Session(engine) as db:
        reports.detach(db, db.get(m.Spool, spool))
        db.commit()
    step(env, "print 5")
    assert jobs(engine)[0].seen == [{"slot_id": slot, "spool_id": None}]
    with Session(engine) as db:
        reports.attach(db, db.get(m.Spool, spool), db.get(m.Slot, slot))
        db.commit()
    step(env, "progress 20")
    assert jobs(engine)[0].seen == [{"slot_id": slot, "spool_id": spool}]


def test_missing_metadata_leaves_the_job_for_review(env, quiet):
    engine, printer, (_pid, spool, _) = env
    step(env, "print 5")
    state = printer.load()
    printer.save({**state, "files": {}})
    step(env, "finish")
    consumption.book(jobs(engine)[0].id)
    assert jobs(engine)[0].booking == "review"
    assert remaining(engine, spool) == 500


def test_the_check_at_print_start_uses_the_metadata(env, quiet):
    engine, _printer, (_pid, spool, _) = env
    step(env, "print 600")
    job = jobs(engine)[0]
    consumption.check(job.id, pause=lambda s: None)
    check = jobs(engine)[0].check
    assert check["status"] == "short"
    assert check["items"][0]["spool_id"] == spool
    assert check["items"][0]["planned"] == 600


def test_check_pending_includes_prusa_printers(env, monkeypatch):
    engine, _printer, (_pid, _, _) = env
    monkeypatch.setattr(consumption, "book_pending", lambda pid: None)
    started = []
    monkeypatch.setattr(consumption, "check", lambda job_id: started.append(job_id))
    step(env, "print 5")
    assert started == [jobs(engine)[0].id]


def test_an_idle_printer_is_online(env, quiet):
    engine, _printer, (pid, _, _) = env
    version = reports.version
    assert not step(env)
    with Session(engine) as db:
        assert db.get(m.Printer, pid).status == "online"
    assert reports.version > version
    # Nothing changed: no refresh for clients.
    version = reports.version
    step(env)
    assert reports.version == version


def test_the_live_view_shows_state_and_file(env, quiet):
    engine, _printer, (pid, _, _) = env
    version = reports.version
    step(env, "print 5")
    assert prusalink.live[pid]["state"] == "PRINTING"
    assert prusalink.live[pid]["file"] == "Benchy.bgcode"
    assert prusalink.live[pid]["nozzle"] == 215.0
    assert reports.version > version
    with Session(engine) as db:
        assert db.get(m.Printer, pid).status == "online"


def test_stale_workers_stop(env, quiet):
    _engine, _printer, (pid, _, _) = env
    with pytest.raises(ingest.Superseded):
        prusalink.apply(pid, 6, {"printer": {"state": "IDLE"}}, None)
    with pytest.raises(ingest.Superseded):
        prusalink.load(pid, 6)


# Worker


def wait_for(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def status_of(engine, pid):
    with Session(engine) as db:
        return db.get(m.Printer, pid).status


def run_worker(pid):
    stop = threading.Event()
    thread = threading.Thread(target=prusalink.worker, args=(pid, 7, stop))
    thread.start()
    return stop, thread


def test_the_worker_polls_until_stopped(env, quiet):
    engine, printer, (pid, _, _) = env
    stop, thread = run_worker(pid)
    try:
        assert wait_for(lambda: status_of(engine, pid) == "online")
        assert "/api/v1/status" in printer.requests
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive()


def test_wrong_credentials_wait_for_new_settings(env, quiet):
    engine, printer, (pid, _, _) = env
    with Session(engine) as db:
        db.get(m.Printer, pid).set_code("wrong")
        db.commit()
    stop, thread = run_worker(pid)
    try:
        assert wait_for(lambda: status_of(engine, pid) == "auth_error")
        count = len(printer.requests)
        time.sleep(0.3)
        assert len(printer.requests) == count  # no retries with the same login
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive()


def test_an_unreachable_printer_is_offline(env, quiet, monkeypatch):
    engine, _printer, (pid, _, _) = env
    with Session(engine) as db:
        db.get(m.Printer, pid).host = "127.0.0.1:9"
        db.get(m.Printer, pid).status = "online"
        db.commit()
    stop, thread = run_worker(pid)
    try:
        assert wait_for(lambda: status_of(engine, pid) == "offline")
    finally:
        stop.set()
        thread.join(5)


def test_the_supervisor_starts_one_worker_per_prusa_printer(env):
    engine, _printer, (pid, _, _) = env
    with Session(engine) as db:
        targets = transport.wanted(db)
    assert targets[("prusa", pid, 7)] == (prusalink.worker, (pid, 7))


# API


def prusa(host, **extra):
    return {
        "name": "MK4S",
        "model": "Prusa MK4S",
        "connection": "prusalink",
        "host": host,
        "login": "maker",
        "code": PASSWORD,
        **extra,
    }


def stock(client):
    brand = client.post("brands", json={"name": "Prusament"}).json()
    product = {
        "brand_id": brand["id"],
        "name": "Galaxy Black",
        "colors": ["#222222"],
        "material": "PLA",
    }
    product_id = client.post("products", json=product).json()["id"]
    spool = {"product_id": product_id, "remaining": 800, "tare": 200, "initial": 1000}
    return [client.post("spools", json=spool).json()["id"] for _ in range(2)]


def test_a_prusa_printer_gets_one_slot(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    assert client.post("printers", json=prusa("mk4.local", code="")).status_code == 422
    assert client.post("printers", json=prusa("")).status_code == 422
    assert client.post("printers", json=prusa("mk4.local:8080")).status_code == 201
    result = client.get("printers")
    assert PASSWORD not in result.text
    (p,) = result.json()["printers"]
    assert (p["serial"], p["login"], p["host"]) == ("", "maker", "mk4.local:8080")
    assert p["status"] == "offline" and p["live"] is None
    ((unit),) = p["units"]
    assert unit["kind"] == "prusa" and len(unit["slots"]) == 1
    # Editing the name keeps the stored secret; a new address needs it again.
    edit = prusa("mk4.local:8080", code="", name="Werkstatt")
    assert client.put("printers/1", json=edit).status_code == 200
    moved = prusa("other.local", code="")
    assert client.put("printers/1", json=moved).status_code == 422
    relogin = prusa("mk4.local:8080", code="", login="")
    assert client.put("printers/1", json=relogin).status_code == 422
    assert len(client.get("printers").json()["printers"][0]["units"]) == 1


def test_spools_are_loaded_and_unloaded_by_hand(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    first, second = stock(client)
    client.post("printers", json=prusa("mk4.local"))
    slot = client.get("printers").json()["printers"][0]["units"][0]["slots"][0]
    assert client.post(f"slots/{slot['id']}/assign", json={}).status_code == 409
    url = f"slots/{slot['id']}/assign"
    assert client.post(url, json={"spool_id": first}).status_code == 200
    assert client.post(url, json={"spool_id": second}).status_code == 409
    slot = client.get("printers").json()["printers"][0]["units"][0]["slots"][0]
    assert slot["spool"] == first
    assert slot["report"] == {"material": "PLA", "color": "#222222"}
    # The connection cannot be dropped while a spool is loaded.
    none = {"name": "MK4S", "model": "Prusa MK4S", "connection": "none"}
    assert client.put("printers/1", json=none).json()["detail"] == "slot_occupied"
    assert client.post(f"slots/{slot['id']}/unload").status_code == 200
    assert client.post(f"slots/{slot['id']}/unload").status_code == 409
    assert client.get(f"spools/{first}").json()["slot_id"] is None
    # Unloaded spools wait to be put back, like spools taken out of an AMS.
    assert client.get("printers").json()["removed"] == [first]
    assert client.put("printers/1", json=none).status_code == 200
    p = client.get("printers").json()["printers"][0]
    assert p["units"] == [] and p["login"] == ""
    # And back: a new slot, and the secret is required again.
    assert client.put("printers/1", json=prusa("mk4.local", code="")).status_code == 422
    assert client.put("printers/1", json=prusa("mk4.local")).status_code == 200
    assert len(client.get("printers").json()["printers"][0]["units"]) == 1


def test_bambu_slots_cannot_be_unloaded_by_hand(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    client.post("printers", json=prusa("mk4.local"))
    slot = client.get("printers").json()["printers"][0]["units"][0]["slots"][0]
    assert client.post(f"slots/{slot['id'] + 1}/unload").status_code == 404


def test_bambu_and_prusa_connections_do_not_mix(client, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    bambu = {
        "name": "P1S",
        "model": "P1S",
        "host": "p1s.local",
        "serial": "01P",
        "code": "12345678",
    }
    assert client.post("printers", json=bambu).status_code == 201
    assert client.put("printers/1", json=prusa("mk4.local")).status_code == 409
    assert client.post("printers", json=prusa("mk4.local")).status_code == 201
    assert client.put("printers/2", json=dict(bambu, serial="02P")).status_code == 409
    # Local mode takes no port: MQTT always uses 8883.
    local = dict(bambu, serial="03P", host="p1s.local:1883")
    assert client.post("printers", json=local).status_code == 422


def test_the_connection_test(client, monkeypatch, printer_server):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    _printer, host = printer_server
    body = {"host": host, "login": "maker", "code": PASSWORD}
    result = client.post("printers/probe", json=body).json()
    assert result["ok"] and result["printer"] == "MK4S"
    assert result["serial"] == "DEMO-MK4S"
    wrong = client.post("printers/probe", json=dict(body, code="nope")).json()
    assert wrong == {"ok": False, "reason": "auth"}
    gone = client.post("printers/probe", json=dict(body, host="127.0.0.1:9")).json()
    assert gone == {"ok": False, "reason": "unreachable"}
    assert client.post("printers/probe", json=dict(body, code="")).status_code == 422
    # A saved printer is tested with its stored secret, only at its own address.
    client.post("printers", json=prusa(host))
    saved = dict(body, code="", printer_id=1)
    assert client.post("printers/probe", json=saved).json()["ok"]
    elsewhere = dict(saved, host="127.0.0.1:9")
    assert client.post("printers/probe", json=elsewhere).status_code == 422


# Review fixes


class Admin:
    id = None
    role = "admin"


def settings(**extra):
    from app.printers import Settings

    values = {
        "name": "MK4S",
        "model": "Prusa MK4S",
        "connection": "prusalink",
        "login": "maker",
        **extra,
    }
    return Settings(**values)


def configure(engine, pid, **extra):
    from app import printers

    with Session(engine, expire_on_commit=False) as db:
        return printers.configure(settings(**extra), db, Admin(), pid)


def test_a_finished_answer_fills_in_a_missing_file(env, quiet):
    engine, _, (pid, _spool, _) = env
    printing = {"printer": {"state": "PRINTING"}, "job": {"id": 4, "progress": 50}}
    prusalink.apply(pid, 7, printing, None)
    finished = {"printer": {"state": "FINISHED"}, "job": {"id": 4, "progress": 100}}
    job = {"id": 4, "file": {"name": "A.BGC", "path": "/usb", "display_name": "A"}}
    prusalink.apply(pid, 7, finished, job)
    row = jobs(engine)[0]
    assert (row.file, row.state, row.booking) == ("/usb/A.BGC", "finished", "pending")


def test_a_stale_worker_cannot_bring_back_the_live_view(env, quiet):
    _, _, (pid, _, _) = env
    with pytest.raises(ingest.Superseded):
        prusalink.apply(pid, 6, {"printer": {"state": "PRINTING"}}, None)
    assert pid not in prusalink.live


def test_leaving_prusalink_closes_running_prints(env, quiet):
    engine, _, (pid, spool, _) = env
    step(env, "print 5")
    with Session(engine) as db:
        reports.detach(db, db.get(m.Spool, spool))
        db.commit()
    configure(engine, pid, connection="none")
    job = jobs(engine)[0]
    assert (job.state, job.booking) == ("failed", "review")


def test_a_new_address_closes_running_prints(env, quiet):
    engine, _, (pid, _, _) = env
    step(env, "print 5")
    with Session(engine) as db:
        host = db.get(m.Printer, pid).host
    # A new name keeps the print; a new address closes it for review.
    configure(engine, pid, host=host, name="Renamed")
    assert jobs(engine)[0].state == "running"
    configure(engine, pid, host="other.local", code=PASSWORD)
    assert jobs(engine)[0].booking == "review"


def test_job_numbers_are_local_to_each_address(env, quiet, monkeypatch):
    engine, _, (pid, spool, _) = env
    step(env, "print 5")
    first = jobs(engine)[0]
    status = {"printer": {"state": "PRINTING"}, "job": {"id": 1}}
    detail = {"id": 1, "file": {"name": "NEW.BGC", "path": "/usb"}}

    def report(state):
        with Session(engine) as db:
            p = db.get(m.Printer, pid)
            prusalink.track(db, p, {**status, "printer": {"state": state}}, detail)
            db.commit()

    configure(engine, pid, host="other.local", code=PASSWORD)
    report("PRINTING")
    old, new = jobs(engine)
    assert old.booking == "review"
    assert (new.state, new.task, new.prusa_host) == ("running", "1", "other.local")
    report("FINISHED")
    monkeypatch.setattr(pc, "usage", lambda *_: pc.filaments({"filament used [g]": 8}))
    consumption.book(new.id)
    assert remaining(engine, spool) == 492
    report("PRINTING")
    configure(engine, pid, host=first.prusa_host, code=PASSWORD)
    report("PRINTING")
    assert len(jobs(engine)) == 2


def test_pending_job_does_not_read_metadata_from_another_host(env, quiet, monkeypatch):
    engine, _, (pid, spool, _) = env
    step(env, "print 5")
    step(env, "finish")
    configure(engine, pid, host="other.local", code=PASSWORD)
    monkeypatch.setattr(pc, "usage", lambda *_: pytest.fail("wrong printer"))
    consumption.book(jobs(engine)[0].id)
    assert jobs(engine)[0].booking == "review"
    assert remaining(engine, spool) == 500


def test_restore_infers_only_missing_job_addresses(client):
    import json
    from contextlib import contextmanager
    from io import BytesIO
    from zipfile import ZipFile

    from app import backups
    from app.db import database
    from app.main import app

    pid = client.post("printers", json=prusa("New.local")).json()["id"]
    raw = client.get("backups/" + client.post("backups").json()["name"]).content
    with ZipFile(BytesIO(backups.cipher().decrypt(raw))) as archive:
        obj = json.loads(archive.read("database.json"))
    job = {
        "printer_id": pid,
        "name": "Benchy",
        "file": "/usb/BENCHY.BGC",
        "state": "finished",
        "booking": "booked",
        "task": "1",
    }
    obj["tables"]["jobs"] = [dict(job, id=1), dict(job, id=2, prusa_host="old.local")]
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("database.json", json.dumps(obj))
    with contextmanager(app.dependency_overrides[database])() as db:
        backups.restore_data(db, backups.cipher().encrypt(buf.getvalue()))
        assert list(db.scalars(select(m.Job.prusa_host).order_by(m.Job.id))) == [
            "new.local",
            "old.local",
        ]


def test_a_spool_loaded_late_joins_the_running_print(env, quiet):
    from app import printers

    engine, _, (_pid, spool, slot) = env
    with Session(engine) as db:
        reports.detach(db, db.get(m.Spool, spool))
        db.commit()
    step(env, "print 5")
    with Session(engine, expire_on_commit=False) as db:
        body = printers.Assignment(spool_id=spool)
        printers.assign(slot, body, db, Admin())
    assert jobs(engine)[0].seen == [{"slot_id": slot, "spool_id": spool}]


def test_refused_logins_still_lose_running_prints(env, quiet, monkeypatch):
    engine, _, (pid, _, _) = env
    step(env, "print 5")
    with Session(engine) as db:
        db.get(m.Printer, pid).set_code("wrong")
        db.commit()
    monkeypatch.setattr(prusalink, "LOST_SECONDS", -1)
    stop, thread = run_worker(pid)
    try:
        assert wait_for(lambda: jobs(engine)[0].booking == "review")
        assert status_of(engine, pid) == "auth_error"
    finally:
        stop.set()
        thread.join(5)


def test_the_stored_secret_needs_the_stored_login(client, monkeypatch, printer_server):
    monkeypatch.setenv("SECRET_KEY", "e" * 40)
    _, host = printer_server
    client.post("printers", json=prusa(host))
    saved = {"host": host, "login": "maker", "code": "", "printer_id": 1}
    assert client.post("printers/probe", json=saved).json()["ok"]
    as_key = dict(saved, login="")
    assert client.post("printers/probe", json=as_key).status_code == 422
