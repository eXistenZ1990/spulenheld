"""Send new alerts once to webhook, ntfy and email channels."""

import json
import logging
import os
import smtplib
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Literal

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, HTTPException
from pydantic import Field, model_validator
from sqlalchemy import delete as delete_notices
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from . import models as m
from . import overview
from . import schemas as s
from .auth import DB, Viewer
from .db import engine
from .net import NoRedirect
from .printers import admin

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Notifications"])

DEFAULT_SECONDS = 60
SECURITY = ("starttls", "ssl", "none")

TEXT = {
    "de": {
        "title": "Spulenheld: neue Warnungen",
        "test": "Spulenheld: Testnachricht",
        "testBody": "Dieser Kanal ist eingerichtet.",
        "low": "{} ist fast leer ({:g} g).",
        "maintenance": "{}: Wartung fällig ({} Tage, {} Druckstunden).",
        "dry": "{} sollte getrocknet werden.",
        "shop": "{} nachkaufen: {} Spule(n) fehlen.",
        "humid": "{} · {}: Feuchtestufe {:g}.",
        "job": "Druck „{}“: Verbrauch bitte prüfen.",
        "short": "Druck „{}“ auf {}: Filament reicht nicht. {}",
        "shortItem": "{} hat {:g} g, gebraucht {:g} g",
    },
    "en": {
        "title": "Spulenheld: new alerts",
        "test": "Spulenheld: test message",
        "testBody": "This channel is set up.",
        "low": "{} is almost empty ({:g} g).",
        "maintenance": "{}: maintenance due ({} days, {} print hours).",
        "dry": "{} should be dried.",
        "shop": "Restock {}: {} spool(s) missing.",
        "humid": "{} · {}: humidity level {:g}.",
        "job": "Print “{}”: please review the usage.",
        "short": "Print “{}” on {}: not enough filament. {}",
        "shortItem": "{} has {:g} g, needs {:g} g",
    },
}


def words():
    return TEXT.get(os.getenv("NOTIFY_LANGUAGE", "de"), TEXT["de"])


def describe(product):
    return " ".join(
        x for x in (product.material, product.name, product.color_name) if x
    )


def units(db) -> list[tuple[str, str, m.Ams]]:
    """Printer name, printer status and unit of every AMS-like unit."""
    rows = db.execute(
        select(m.Printer.name, m.Printer.status, m.Ams)
        .join(m.Ams, m.Ams.printer_id == m.Printer.id)
        .where(m.Ams.kind != "external")
    )
    return [(name, status, unit) for name, status, unit in rows]


def humid(unit: m.Ams, limit: int) -> bool:
    return unit.humidity is not None and unit.humidity >= limit


def unresolved(db) -> set[str]:
    """Alerts that are not current but not resolved either.

    Only an online printer raises humidity alerts, so a printer switched off at
    night would otherwise drop the alert and send it again every morning. A
    notice goes only once a known reading is below the limit or the unit is
    gone. Shop alerts wait for fresh prices in the same way.
    """
    from .offers import undecided_alerts

    rules = db.get(m.Limits, 1) or overview.Thresholds()
    humidity = {
        f"humid:{unit.id}"
        for _, _, unit in units(db)
        if unit.humidity is None or humid(unit, rules.humidity)
    }
    return humidity | undecided_alerts(db)


def alerts(db) -> dict[str, str]:
    """Current alerts keyed by a stable identity, so each is sent once."""
    w = words()
    data = overview.summarize(db)
    products = {p.id: p for p in db.scalars(select(m.Product))}
    short = [i for job in data["short"] for i in job["items"]]
    ids = set(data["low"]) | set(data["dry"]) | {i["spool_id"] for i in short}
    spools = {x.id: x for x in db.scalars(select(m.Spool).where(m.Spool.id.in_(ids)))}

    def label(sid):
        # A check result can name a spool that was deleted during the print.
        spool = spools.get(sid)
        if spool is None:
            return f"#{sid}"
        return f"S-{sid:04} {describe(products[spool.product_id])}"

    from .offers import shop_alerts

    out = shop_alerts(db, os.getenv("NOTIFY_LANGUAGE") == "en")
    for printer in data["maintenance"]:
        if printer["due"]:
            out[f"maintenance:{printer['id']}"] = w["maintenance"].format(
                printer["name"], printer["days"], printer["hours"]
            )
    for sid in data["low"]:
        out[f"low:{sid}"] = w["low"].format(label(sid), spools[sid].remaining)
    for sid in data["dry"]:
        out[f"dry:{sid}"] = w["dry"].format(label(sid))
    for item in data["shopping"]:
        product = products[item["id"]]
        out[f"shop:{product.id}"] = w["shop"].format(describe(product), item["need"])
    limit = data["limits"].humidity
    for name, status, unit in units(db):
        if status == "online" and humid(unit, limit):
            out[f"humid:{unit.id}"] = w["humid"].format(name, unit.kind, unit.humidity)
    for job in db.scalars(select(m.Job).filter_by(booking="review")):
        out[f"job:{job.id}"] = w["job"].format(job.name)
    for item in data["short"]:
        details = "; ".join(
            w["shortItem"].format(
                label(i["spool_id"]), round(i["remaining"], 1), round(i["needed"], 1)
            )
            for i in item["items"]
        )
        out[f"short:{item['id']}"] = w["short"].format(
            item["name"], item["printer"], details + "."
        )
    return out


opener = urllib.request.build_opener(NoRedirect)


def post(url: str, body: bytes, headers: dict[str, str]):
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with opener.open(request, timeout=10) as response:
        response.read(1024)


def smtp_security() -> str:
    """SMTP_SECURITY in any case; an unknown value never falls back to plain."""
    value = (os.getenv("SMTP_SECURITY") or "starttls").strip().lower()
    if value not in SECURITY:
        logger.error("SMTP_SECURITY %r is not starttls, ssl or none", value)
        raise ValueError("SMTP_SECURITY must be starttls, ssl or none")
    return value


def mail(target: str, title: str, text: str):
    host = os.getenv("SMTP_HOST")
    if not host:
        raise RuntimeError("SMTP_HOST missing")
    user = os.getenv("SMTP_USER", "")
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = os.getenv("SMTP_FROM") or user
    msg["To"] = target
    msg.set_content(text)
    security = smtp_security()
    port = int(os.getenv("SMTP_PORT") or (465 if security == "ssl" else 587))
    context = ssl.create_default_context()
    smtp = (
        smtplib.SMTP_SSL(host, port, timeout=15, context=context)
        if security == "ssl"
        else smtplib.SMTP(host, port, timeout=15)
    )
    with smtp:
        if security == "starttls":
            smtp.starttls(context=context)
        if user:
            smtp.login(user, os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def deliver(channel: m.Channel, title: str, items: list[tuple[str, str]]):
    text = "\n".join(t for _, t in items)
    secret = channel.secret and m.cipher().decrypt(channel.secret).decode()
    auth = {"Authorization": "Bearer " + secret} if secret else {}
    if channel.kind == "email":
        mail(channel.target, title, text)
    elif channel.kind == "ntfy":
        post(
            channel.target,
            text.encode(),
            {"Title": title.encode().decode("latin-1"), "Tags": "spool", **auth},
        )
    else:
        payload = {
            "title": title,
            "message": text,
            "alerts": [{"key": k, "text": t} for k, t in items],
        }
        post(
            channel.target,
            json.dumps(payload).encode(),
            {"Content-Type": "application/json", **auth},
        )


def failure(exc: BaseException) -> str:
    """A translatable kind of delivery failure, without details or secrets."""
    if isinstance(exc, smtplib.SMTPAuthenticationError) or (
        isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403)
    ):
        return "auth"
    if isinstance(exc, urllib.error.HTTPError):
        return "refused"
    if isinstance(exc, TimeoutError) or isinstance(
        getattr(exc, "reason", None), TimeoutError
    ):
        return "timeout"
    if isinstance(
        exc, (urllib.error.URLError, ConnectionError, smtplib.SMTPConnectError)
    ):
        return "unreachable"
    if isinstance(exc, (ValueError, KeyError, InvalidToken)):
        return "config"
    return "error"


def attempt(channel, title, items) -> bool:
    try:
        deliver(channel, title, items)
        channel.status = "ok"
        return True
    except Exception as exc:  # noqa: BLE001 - report per channel without leaking secrets
        channel.status = failure(exc)
        logger.warning("Notification channel %s failed: %s", channel.id, channel.status)
        return False
    finally:
        channel.checked = m.utcnow()


def check(db) -> int:
    """Send each channel the alerts it has not received yet.

    Notice keys are "<channel id>:<alert key>", so a channel that failed keeps
    getting the alert on later checks while the others are not repeated.
    Commits before the first and after each delivery: a slow target must not
    hold SQLite's only write lock, nor undo what other channels received.
    Returns the number of distinct alerts delivered in this check.
    """
    current = alerts(db)
    kept = current.keys() | unresolved(db)
    sent: dict[int, set[str]] = {}
    for notice in db.scalars(select(m.Notice)):
        channel, _, key = notice.key.partition(":")
        if key in kept and channel.isdigit():
            sent.setdefault(int(channel), set()).add(key)
        else:
            db.delete(notice)
    db.commit()
    delivered: set[str] = set()
    title = words()["title"]
    for cid in db.scalars(select(m.Channel.id).filter_by(enabled=True)).all():
        done = sent.get(cid, set())
        new = [(k, v) for k, v in sorted(current.items()) if k not in done]
        # Read it now: earlier deliveries took time in which it may have changed.
        channel = new and db.scalar(
            select(m.Channel)
            .filter_by(id=cid, enabled=True)
            .execution_options(populate_existing=True)
        )
        if not channel:
            continue
        if attempt(channel, title, new):
            db.add_all(m.Notice(key=f"{cid}:{k}") for k, _ in new)
            delivered.update(k for k, _ in new)
        try:
            db.commit()
        except StaleDataError:
            db.rollback()  # the channel was deleted during its delivery
    return len(delivered)


# Set to run a check before the interval ends, e.g. when a print turns out short.
nudge = threading.Event()


def wake() -> None:
    nudge.set()


def interval() -> int:
    """NOTIFY_SECONDS; 0 or less switches notifications off."""
    raw = os.getenv("NOTIFY_SECONDS", "").strip()
    if not raw:
        return DEFAULT_SECONDS
    try:
        return max(0, int(raw))
    except ValueError:
        logger.warning("NOTIFY_SECONDS is not a number; using %s", DEFAULT_SECONDS)
        return DEFAULT_SECONDS


def loop(stop: threading.Event):
    seconds = interval()
    if seconds == 0:
        return
    while True:
        nudge.wait(seconds)
        nudge.clear()
        if stop.is_set():
            return
        try:
            with Session(engine) as db:
                check(db)
        except Exception:  # noqa: BLE001 - keep the loop alive
            logger.warning("Notification check failed")


class ChannelIn(s.Input):
    kind: Literal["webhook", "ntfy", "email"]
    name: s.Name
    target: str = Field(min_length=3, max_length=500)
    secret: str | None = Field(default=None, max_length=500)
    enabled: bool = True

    @model_validator(mode="after")
    def address(self):
        target = self.target.strip()
        if self.kind == "email":
            ok = "@" in target and not any(c in target for c in " \r\n,;<>")
        else:
            parts = urllib.parse.urlsplit(target)
            ok = parts.scheme in ("http", "https") and bool(parts.hostname)
            ok = ok and not parts.username and not parts.password
        if not ok:
            raise ValueError("target")
        self.target = target
        return self


def present(c: m.Channel):
    return {
        "id": c.id,
        "kind": c.kind,
        "name": c.name,
        "target": c.target,
        "enabled": c.enabled,
        "secret": c.secret is not None,
        "status": c.status,
        "checked": c.checked,
    }


def find(db, cid):
    channel = db.get(m.Channel, cid)
    if channel is None:
        raise HTTPException(404)
    return channel


@router.get("/channels")
def listing(db: DB, user: Viewer):
    admin(user)
    return {
        "channels": [present(c) for c in db.scalars(select(m.Channel))],
        "smtp": bool(os.getenv("SMTP_HOST")),
    }


def store(db, channel, body: ChannelIn):
    channel.kind, channel.name = body.kind, body.name
    channel.target, channel.enabled = body.target, body.enabled
    if body.secret is not None:
        try:
            channel.secret = (
                m.cipher().encrypt(body.secret.encode()) if body.secret else None
            )
        except ValueError:
            raise HTTPException(503, "SECRET_KEY")
    channel.status = ""
    db.add(channel)
    db.commit()
    return present(channel)


@router.post("/channels", status_code=201)
def create(body: ChannelIn, db: DB, user: Viewer):
    admin(user)
    return store(db, m.Channel(secret=None), body)


@router.put("/channels/{cid}")
def update(cid: int, body: ChannelIn, db: DB, user: Viewer):
    admin(user)
    return store(db, find(db, cid), body)


@router.delete("/channels/{cid}", status_code=204)
def delete(cid: int, db: DB, user: Viewer):
    admin(user)
    db.delete(find(db, cid))
    db.execute(delete_notices(m.Notice).where(m.Notice.key.startswith(f"{cid}:")))
    db.commit()


@router.post("/channels/{cid}/test")
def test(cid: int, db: DB, user: Viewer):
    admin(user)
    channel = find(db, cid)
    w = words()
    ok = attempt(channel, w["test"], [("test", w["testBody"])])
    db.commit()
    return present(channel) | {"ok": ok}
