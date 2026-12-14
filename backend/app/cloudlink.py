"""One read-only Bambu Cloud MQTT connection per account.

The only message ever published is the pushall status request, at most once
per PUSH_INTERVAL per printer, also across reconnects. Errors back off
exponentially; HTTP 403/429 and broker rejections pause the account.
"""

import logging
import random
import ssl
import threading
import time
from collections.abc import Callable

import paho.mqtt.client as mqtt
from sqlalchemy.orm import Session

from . import cloud, reports
from .db import engine
from .ingest import PUSH, Superseded, receive

__all__ = ["Superseded", "account_worker", "credentials"]
from .models import CloudAccount, Printer

logger = logging.getLogger(__name__)
PUSH_INTERVAL = 300
STALE_AFTER = 900
RENEW_BEFORE = 7 * 24 * 3600
FIRST_DELAY = 30.0
MAX_DELAY = 3600.0
STABLE_AFTER = 120
EXPIRY_CHECK = 3600
AUTH_REJECTED = {4, 5, 134, 135}

Serials = dict[str, tuple[int, int]]
last_push: dict[str, float] = {}
push_lock = threading.Lock()


def mark(
    aid: int,
    revision: int,
    serials: Serials,
    status: str,
    message: str = "",
    retry_at: float | None = None,
    printers: str | None = None,
) -> None:
    """Store the account state and mirror it on the account's printers.

    printers=None keeps printer states except stale cloud_* warnings.
    """
    with reports.lock, Session(engine) as db:
        account = db.get(CloudAccount, aid)
        if not account or account.revision != revision:
            raise Superseded()
        account.status, account.message, account.retry_at = status, message, retry_at
        for pid, prev in serials.values():
            p = db.get(Printer, pid)
            if not p or p.revision != prev or p.connection != "cloud":
                continue
            target = printers or (
                "offline" if p.status.startswith("cloud_") else p.status
            )
            if p.status != target:
                p.status = target
        if db.dirty:
            db.commit()
            reports.changed()


renew_locks: dict[int, threading.Lock] = {}
renew_guard = threading.Lock()


def renew_lock(aid: int) -> threading.Lock:
    with renew_guard:
        return renew_locks.setdefault(aid, threading.Lock())


def load(aid: int, revision: int) -> tuple[str, str, str, str, str, float]:
    with Session(engine) as db:
        account = db.get(CloudAccount, aid)
        if not account or account.revision != revision:
            raise Superseded()
        return (
            account.region,
            account.username,
            account.client_id,
            account.token(),
            account.refresh_token(),
            account.expires,
        )


def credentials(aid: int, revision: int, force: bool) -> tuple[str, str, str, str]:
    """Return region, MQTT user, token and client id; renew the token if due.

    Renewals are serialized per account and re-read the stored token first, so
    an overlapping worker never spends the same refresh token twice.
    """
    region, user, client_id, token, refresh, expires = load(aid, revision)
    if not force and expires - time.time() >= RENEW_BEFORE:
        return region, user, token, client_id
    with renew_lock(aid):
        region, user, client_id, current, refresh, expires = load(aid, revision)
        if current != token and expires - time.time() >= RENEW_BEFORE:
            return region, user, current, client_id
        try:
            renewed = cloud.renew(region, refresh)
        except cloud.CloudError as error:
            if error.kind == "blocked" or force or expires <= time.time():
                raise
            return region, user, current, client_id
        with reports.lock, Session(engine) as db:
            account = db.get(CloudAccount, aid)
            if not account or account.revision != revision:
                raise Superseded()
            account.set_tokens(renewed.access, renewed.refresh, renewed.expires)
            db.commit()
    return region, user, renewed.access, client_id


def request_status(client, serial: str) -> None:
    """Publish pushall if due. This is the only publish in cloud mode."""
    now = time.monotonic()
    with push_lock:
        if now - last_push.get(serial, -PUSH_INTERVAL) < PUSH_INTERVAL:
            return
        last_push[serial] = now
    client.publish(f"device/{serial}/request", PUSH)


def make_client(client_id: str):
    return mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        reconnect_on_failure=False,
    )


def connect_once(aid, revision, serials: Serials, stop, factory, force) -> float:
    """Run one broker session. Returns how long it stayed connected."""
    region, user, token, client_id = credentials(aid, revision, force)
    client = factory(client_id)
    client.username_pw_set(user, token)
    client.tls_set_context(ssl.create_default_context())
    state = {"up": 0.0, "rejected": False}
    seen: dict[str, float] = {}
    offline: set[str] = set()

    def connected(c, userdata, flags, reason, properties=None):
        if reason.is_failure:
            state["rejected"] = getattr(reason, "value", reason) in AUTH_REJECTED
            c.disconnect()
            return
        state["up"] = time.monotonic()
        mark(aid, revision, serials, "online")
        for serial in serials:
            c.subscribe(f"device/{serial}/report")
            seen[serial] = state["up"]
            request_status(c, serial)

    def message(c, userdata, msg):
        parts = msg.topic.split("/")
        if len(parts) != 3 or parts[0] != "device" or parts[2] != "report":
            return
        target = serials.get(parts[1])
        if target:
            receive(*target, msg.payload, online=True)
            seen[parts[1]] = time.monotonic()
            offline.discard(parts[1])

    client.on_connect = connected
    client.on_message = message
    client.connect_timeout = 10
    try:
        client.connect(cloud.broker(region), 8883, keepalive=60)
        checked = time.monotonic()
        while not stop.is_set() and client.loop(timeout=1) == mqtt.MQTT_ERR_SUCCESS:
            if not state["up"]:
                continue
            if time.monotonic() - checked > EXPIRY_CHECK:
                # Long sessions never pass credentials(); reconnect to renew.
                checked = time.monotonic()
                if load(aid, revision)[5] - time.time() < RENEW_BEFORE:
                    break
            for serial, (pid, prev) in serials.items():
                request_status(client, serial)
                if (
                    serial not in offline
                    and time.monotonic() - seen[serial] > STALE_AFTER
                ):
                    offline.add(serial)
                    stale(pid, prev)
    except (OSError, ssl.SSLError):
        pass  # network failure: the caller backs off
    finally:
        client.disconnect()
    if state["rejected"]:
        raise cloud.CloudError("rejected")
    return time.monotonic() - state["up"] if state["up"] else 0.0


def stale(pid: int, revision: int) -> None:
    with reports.lock, Session(engine) as db:
        p = db.get(Printer, pid)
        if p and p.revision == revision and p.status == "online":
            p.status = "offline"
            db.commit()
            reports.changed()


def resume(aid: int, revision: int, serials: Serials, stop: threading.Event) -> bool:
    """Honor an expired token or a running block before connecting again."""
    with Session(engine) as db:
        account = db.get(CloudAccount, aid)
        if not account or account.revision != revision:
            return False
        status, retry_at = account.status, account.retry_at or 0
    try:
        if status == "expired":
            mark(aid, revision, serials, "expired", "", None, "cloud_expired")
            stop.wait()
            return False
        if status == "blocked" and retry_at > time.time():
            mark(aid, revision, serials, "blocked", "http", retry_at, "cloud_blocked")
            return not stop.wait(retry_at - time.time())
    except Superseded:
        return False
    return True


def account_worker(
    aid: int,
    revision: int,
    printers: tuple[tuple[int, int, str], ...],
    stop: threading.Event,
    factory: Callable = make_client,
) -> None:
    """Never let the thread die on errors: the supervisor would restart it at once."""
    delay = FIRST_DELAY
    while not stop.is_set():
        try:
            run(aid, revision, printers, stop, factory)
            return
        except Superseded:
            return
        except Exception:  # noqa: BLE001 - e.g. a locked database; back off
            logger.warning("Cloud worker failed for account %s", aid)
        if stop.wait(delay):
            return
        delay = min(MAX_DELAY, delay * 2)


def run(
    aid: int,
    revision: int,
    printers: tuple[tuple[int, int, str], ...],
    stop: threading.Event,
    factory: Callable,
) -> None:
    serials: Serials = {serial: (pid, prev) for pid, prev, serial in printers}
    if not resume(aid, revision, serials, stop):
        return
    delay: float = FIRST_DELAY
    wait: float
    rejected = 0
    while not stop.is_set():
        try:
            uptime = connect_once(aid, revision, serials, stop, factory, rejected > 0)
            rejected = 0
            if stop.is_set():
                return
            if uptime > STABLE_AFTER:
                delay = FIRST_DELAY
            status, message, wait = ("connecting" if uptime else "error"), "", delay
        except Superseded:
            return
        except cloud.CloudError as error:
            if error.kind == "rejected" and rejected == 0:
                rejected = 1
                status, message, wait = "connecting", "", delay
            elif error.kind in ("expired", "rejected", "credentials"):
                try:
                    mark(aid, revision, serials, "expired", "", None, "cloud_expired")
                except Superseded:
                    return
                stop.wait()
                return
            elif error.kind == "blocked":
                wait = max(error.retry_after or 0, delay, cloud.BLOCK_SECONDS)
                status, message = "blocked", "http"
            else:
                status, message, wait = "error", "", delay
        except Exception:  # noqa: BLE001 - never retry in a tight loop
            logger.warning("Cloud connection failed for account %s", aid)
            status, message, wait = "error", "", delay
        wait *= random.uniform(1.0, 1.25)  # jitter never shortens a pause
        printers_status = {"blocked": "cloud_blocked", "error": "offline"}.get(status)
        try:
            mark(
                aid,
                revision,
                serials,
                status,
                message,
                time.time() + wait,
                printers_status,
            )
        except Superseded:
            return
        delay = min(MAX_DELAY, delay * 2)
        if stop.wait(wait):
            return
