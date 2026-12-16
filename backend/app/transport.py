import logging
import os
import socket
import ssl
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager

import paho.mqtt.client as mqtt
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import cloudlink, prusalink
from .db import engine
from .ingest import PUSH, Superseded, receive, set_status, update
from .models import CloudAccount, Printer

logger = logging.getLogger(__name__)


class PinnedTLS(ssl.SSLContext):
    """Compare the peer on the actual TLS socket before paho sends CONNECT."""

    def wrap_socket(self, *args, **kwargs):
        kwargs["do_handshake_on_connect"] = True
        sock = super().wrap_socket(*args, **kwargs)
        try:
            self.check_peer(sock.getpeercert(binary_form=True))
        except Exception:
            sock.close()
            raise
        return sock

    check_peer: Callable


def worker(pid, revision, stop):
    delay = 1

    def status(value):
        set_status(pid, revision, value)

    def pin(der):
        def verify(db, p):
            if not p.verify:
                return
            if not p.certificate:
                p.certificate = der
            elif p.certificate != der:
                raise ssl.SSLError("Certificate changed")

        update(pid, revision, verify)

    while not stop.is_set():
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False
        )
        failure = "offline"
        last = 0.0
        try:
            with Session(engine) as db:
                p = db.get(Printer, pid)
                if not p or p.revision != revision or p.connection != "local":
                    return
                serial = p.serial
                host = p.host
                client.username_pw_set(
                    "bblp", p.cipher().decrypt(p.encrypted_code).decode()
                )
            ctx = PinnedTLS(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            ctx.check_peer = pin
            client.tls_set_context(ctx)
            client.tls_insecure_set(True)

            def request(client=client, serial=serial):
                nonlocal last
                client.publish(f"device/{serial}/request", PUSH)
                last = time.monotonic()

            def connected(c, userdata, flags, reason, properties, serial=serial):
                nonlocal failure, delay
                if reason.is_failure:
                    failure = "auth_error"
                    c.disconnect()
                    return
                delay = 1
                status("online")
                c.subscribe(f"device/{serial}/report")
                request()

            def message(c, userdata, msg):
                receive(pid, revision, msg.payload)

            client.on_connect = connected
            client.on_message = message
            client.connect_timeout = 5
            client.connect(host, 8883, keepalive=30)
            start = time.monotonic()
            while (
                not stop.is_set() and client.loop(timeout=0.5) == mqtt.MQTT_ERR_SUCCESS
            ):
                if last and time.monotonic() - last > 300:
                    request()
                if not last and time.monotonic() - start > 10:
                    break
        except ssl.SSLError:
            failure = "cert_error"
        except (OSError, ValueError):
            pass
        except Exception:  # noqa: BLE001 - isolate device failures without logging secrets
            failure = "config_error"
        finally:
            client.disconnect()
        try:
            status(failure)
        except Superseded:
            return
        if stop.wait(delay):
            return
        delay = min(120, delay * 2)


def wanted(db) -> dict[tuple, tuple]:
    """Map each desired connection to its worker target and arguments."""
    result: dict[tuple, tuple] = {}
    for pid, revision in db.execute(
        select(Printer.id, Printer.revision).filter_by(connection="local")
    ):
        result[("local", pid, revision)] = (worker, (pid, revision))
    for pid, revision in db.execute(
        select(Printer.id, Printer.revision).filter_by(connection="prusalink")
    ):
        result[("prusa", pid, revision)] = (prusalink.worker, (pid, revision))
    for aid, revision in db.execute(select(CloudAccount.id, CloudAccount.revision)):
        printers = tuple(
            tuple(row)
            for row in db.execute(
                select(Printer.id, Printer.revision, Printer.serial)
                .filter_by(connection="cloud", account_id=aid)
                .order_by(Printer.id)
            )
        )
        if printers:
            key = ("cloud", aid, revision, printers)
            result[key] = (cloudlink.account_worker, (aid, revision, printers))
    return result


def supervise(stop):
    workers: dict[tuple, tuple[threading.Event, threading.Thread]] = {}
    retiring: dict[tuple, threading.Thread] = {}
    while not stop.is_set():
        try:
            with Session(engine) as db:
                targets = wanted(db)
            for key, (flag, thread) in list(workers.items()):
                if key not in targets or not thread.is_alive():
                    flag.set()
                    del workers[key]
                    if key[0] == "cloud" and thread.is_alive():
                        retiring[key] = thread
            retiring = {k: t for k, t in retiring.items() if t.is_alive()}
            # One broker session per account: wait until a replaced worker
            # has disconnected, so it cannot displace its successor.
            busy = {key[1] for key in retiring}
            for key in targets.keys() - workers.keys():
                if key[0] == "cloud" and key[1] in busy:
                    continue
                target, args = targets[key]
                flag = threading.Event()
                thread = threading.Thread(
                    target=target, args=(*args, flag), daemon=True
                )
                workers[key] = (flag, thread)
                thread.start()
        except Exception:  # noqa: BLE001 - isolate device failures without logging secrets
            logger.warning("Printer supervision unavailable")
        stop.wait(1)
    for flag, thread in workers.values():
        flag.set()


@asynccontextmanager
async def lifespan(app):
    stop = threading.Event()
    if os.getenv("PRINTER_WORKERS", "1") == "1":
        with Session(engine) as db:
            db.query(Printer).update({"status": "offline"})
            db.query(CloudAccount).filter(
                CloudAccount.status.not_in(("expired", "blocked"))
            ).update({"status": "connecting", "retry_at": None})
            db.commit()
        threading.Thread(target=supervise, args=(stop,), daemon=True).start()
    try:
        yield
    finally:
        stop.set()


def discover():
    if os.getenv("DISCOVERY", "0") != "1":
        return []
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", 2021))
        sock.setsockopt(
            socket.IPPROTO_IP,
            socket.IP_ADD_MEMBERSHIP,
            socket.inet_aton("239.255.255.250") + socket.inet_aton("0.0.0.0"),
        )
        sock.settimeout(0.4)
        for port in (2021, 1990):
            search = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:{port}\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: urn:bambulab-com:device:3dprinter:1\r\n\r\n'
            sock.sendto(search.encode(), ("239.255.255.250", port))
        end = time.monotonic() + 5
        while time.monotonic() < end:
            try:
                raw, (host, _) = sock.recvfrom(4096)
            except TimeoutError:
                continue
            fields = {
                k.lower().strip(): v.strip()
                for line in raw.decode(errors="ignore").splitlines()
                if ":" in line
                for k, v in [line.split(":", 1)]
            }
            serial = fields.get("usn", "").removeprefix("uuid:").split("::")[0]
            if serial and b"bambulab" in raw.lower():
                found[serial] = {
                    "host": host,
                    "serial": serial,
                    "model": fields.get("devmodel.bambu.com", ""),
                    "name": fields.get("devname.bambu.com", host),
                }
    return list(found.values())
