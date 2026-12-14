"""Send new alerts once to webhook, ntfy and email channels."""

import json
import logging
import os
import smtplib
import ssl
import threading
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, model_validator
from sqlalchemy import delete as delete_notices
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from . import overview
from . import schemas as s
from .auth import DB, Viewer
from .db import engine
from .printers import admin

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Notifications"])

TEXT = {
    "de": {
        "title": "Spulenheld: neue Warnungen",
        "test": "Spulenheld: Testnachricht",
        "testBody": "Dieser Kanal ist eingerichtet.",
        "low": "{} ist fast leer ({:g} g).",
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

    out = {}
    for sid in data["low"]:
        out[f"low:{sid}"] = w["low"].format(label(sid), spools[sid].remaining)
    for sid in data["dry"]:
        out[f"dry:{sid}"] = w["dry"].format(label(sid))
    for item in data["shopping"]:
        product = products[item["id"]]
        out[f"shop:{product.id}"] = w["shop"].format(describe(product), item["need"])
    limit = data["limits"].humidity
    rows = db.execute(
        select(m.Printer.name, m.Ams)
        .join(m.Ams, m.Ams.printer_id == m.Printer.id)
        .where(m.Printer.status == "online", m.Ams.kind != "external")
    )
    for name, unit in rows:
        if unit.humidity is not None and unit.humidity >= limit:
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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect)


def post(url: str, body: bytes, headers: dict[str, str]):
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with opener.open(request, timeout=10) as response:
        response.read(1024)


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
    security = os.getenv("SMTP_SECURITY", "starttls")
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


def attempt(channel, title, items) -> bool:
    try:
        deliver(channel, title, items)
        channel.status = "ok"
        return True
    except Exception as exc:  # noqa: BLE001 - report per channel without leaking secrets
        channel.status = type(exc).__name__
        logger.warning("Notification channel %s failed: %s", channel.id, channel.status)
        return False
    finally:
        channel.checked = m.utcnow()


def check(db) -> int:
    """Send each channel the alerts it has not received yet.

    Notice keys are "<channel id>:<alert key>", so a channel that failed keeps
    getting the alert on later checks while the others are not repeated.
    Returns the number of distinct alerts delivered in this check.
    """
    current = alerts(db)
    sent: dict[int, set[str]] = {}
    for notice in db.scalars(select(m.Notice)):
        channel, _, key = notice.key.partition(":")
        if key in current and channel.isdigit():
            sent.setdefault(int(channel), set()).add(key)
        else:
            db.delete(notice)
    delivered: set[str] = set()
    title = words()["title"]
    for channel in db.scalars(select(m.Channel).filter_by(enabled=True)):
        done = sent.get(channel.id, set())
        new = [(k, v) for k, v in sorted(current.items()) if k not in done]
        if new and attempt(channel, title, new):
            db.add_all(m.Notice(key=f"{channel.id}:{k}") for k, _ in new)
            delivered.update(k for k, _ in new)
    db.commit()
    return len(delivered)


# Set to run a check before the interval ends, e.g. when a print turns out short.
nudge = threading.Event()


def wake() -> None:
    nudge.set()


def loop(stop: threading.Event):
    seconds = int(os.getenv("NOTIFY_SECONDS", "60"))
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
