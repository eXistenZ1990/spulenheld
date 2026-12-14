"""Admin endpoints for Bambu Cloud accounts (read-only cloud mode)."""

import secrets
import threading
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field
from sqlalchemy import select

from . import cloud, cloudlink, reports
from . import models as m
from . import schemas as s
from .auth import DB, Viewer
from .printers import admin, get

router = APIRouter(tags=["Bambu Cloud"])
LOGIN_COOLDOWN = 10
attempts: dict[str, float] = {}
attempts_lock = threading.Lock()
STATUS = {
    "code": (202, "cloud_code"),
    "tfa": (422, "cloud_tfa"),
    "credentials": (422, "cloud_credentials"),
    "expired": (422, "cloud_expired"),
    "blocked": (429, "cloud_blocked"),
}


class Login(s.Input):
    email: str = Field(pattern=r"^[^@\s]{1,64}@[^@\s]{1,189}$")
    region: Literal["eu", "us", "cn"] = "eu"
    password: str = Field(default="", max_length=256)
    code: str = Field(default="", pattern=r"^(\d{4,8})?$")


def present(a: m.CloudAccount) -> dict:
    return {
        "id": a.id,
        "email": a.email,
        "region": a.region,
        "status": a.status,
        "message": a.message,
        "retry_at": a.retry_at,
        "expires": a.expires,
    }


def fail(error: cloud.CloudError):
    code, detail = STATUS.get(error.kind, (502, "cloud_error"))
    headers = (
        {"Retry-After": str(int(error.retry_after))} if error.retry_after else None
    )
    raise HTTPException(code, detail, headers=headers)


def block(db, account: m.CloudAccount, seconds: float) -> None:
    """Persist a Bambu lockout so restarts and other requests honor it."""
    with reports.lock:
        account.status, account.message = "blocked", "http"
        account.retry_at = time.time() + seconds
        db.commit()
        reports.changed()


def throttle(key: str) -> None:
    """Allow one login attempt per account every LOGIN_COOLDOWN seconds."""
    now = time.monotonic()
    with attempts_lock:
        if now - attempts.get(key, -LOGIN_COOLDOWN) < LOGIN_COOLDOWN:
            raise HTTPException(429, "cloud_wait")
        attempts[key] = now


@router.get("/cloud/accounts")
def accounts(db: DB, user: Viewer):
    admin(user)
    return [present(a) for a in db.scalars(select(m.CloudAccount).order_by("id"))]


@router.post("/cloud/accounts", status_code=201)
def login(body: Login, db: DB, user: Viewer, response: Response):
    admin(user)
    email = body.email.strip().lower()
    if not body.password and not body.code:
        raise HTTPException(422, "cloud_credentials")
    existing = db.scalar(
        select(m.CloudAccount).filter_by(email=email, region=body.region)
    )
    if (
        existing
        and existing.status == "blocked"
        and (existing.retry_at or 0) > time.time()
    ):
        raise HTTPException(429, "cloud_blocked")
    key = f"{body.region}:{email}"
    throttle(key + (":code" if body.code else ":password"))
    try:
        tokens = cloud.login(body.region, email, body.password, body.code)
        username = cloud.mqtt_user(body.region, tokens.access)
    except cloud.CloudError as error:
        if error.kind == "code":
            response.status_code = 202
            return {"code_required": True}
        if error.kind == "blocked":
            pause = error.retry_after or cloud.BLOCK_SECONDS
            with attempts_lock:
                until = time.monotonic() + pause - LOGIN_COOLDOWN
                attempts[key + ":code"] = attempts[key + ":password"] = until
            if existing:
                block(db, existing, pause)
        fail(error)
    with reports.lock:
        # A fresh revision for new accounts: if the database reuses a deleted
        # id, no worker of the old account can match it.
        account = existing or m.CloudAccount(
            email=email, region=body.region, revision=time.time_ns() % 2_000_000_000
        )
        try:
            account.set_tokens(tokens.access, tokens.refresh, tokens.expires)
        except ValueError:
            raise HTTPException(503, "SECRET_KEY")
        account.username = username
        account.client_id = "spulenheld_" + secrets.token_hex(8)
        account.status, account.message, account.retry_at = "connecting", "", None
        account.revision = (account.revision or 0) + 1
        db.add(account)
        db.commit()
        reports.changed()
        return {"id": account.id}


@router.delete("/cloud/accounts/{aid}", status_code=204)
def remove(aid: int, db: DB, user: Viewer):
    admin(user)
    with reports.lock:
        account = get(db, m.CloudAccount, aid)
        if db.scalar(select(m.Printer.id).filter_by(account_id=aid)):
            raise HTTPException(409)
        db.delete(account)
        db.commit()
        reports.changed()


@router.get("/cloud/accounts/{aid}/devices")
def devices(aid: int, db: DB, user: Viewer):
    admin(user)
    account = get(db, m.CloudAccount, aid)
    if account.status == "blocked" and (account.retry_at or 0) > time.time():
        raise HTTPException(429, "cloud_blocked")
    if account.status == "expired":
        raise HTTPException(422, "cloud_expired")
    throttle(f"devices:{aid}")
    try:
        # Renews the token first if it is due, sharing the worker's renew lock.
        region, _, token, _ = cloudlink.credentials(aid, account.revision, False)
        return cloud.devices(region, token)
    except cloudlink.Superseded:
        raise HTTPException(409)
    except cloud.CloudError as error:
        if error.kind == "blocked":
            block(db, account, error.retry_after or cloud.BLOCK_SECONDS)
        fail(error)
