import hashlib
import os
import secrets
import threading
import time
from collections import deque
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from .db import database
from .models import Credential, Event, User
from .schemas import Account, Input, Login

router = APIRouter()
DB = Annotated[Session, Depends(database)]
hasher = PasswordHasher()
SESSION_SECONDS = 7 * 86400  # web sessions; extended while in use
API_SECONDS = 31536000


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def credential(request: HTTPConnection, db: DB):
    header = request.headers.get("authorization", "")
    token = (
        header.removeprefix("Bearer ") if header else request.cookies.get("session", "")
    )
    return db.scalar(
        select(Credential)
        .filter_by(digest=digest(token), api=bool(header))
        .where(Credential.expires > time.time())
    )


def current(request: Request, db: DB) -> User:
    c = credential(request, db)
    user = db.get(User, c.user_id) if c else None
    if not user:
        raise HTTPException(401)
    extend(request, db, c)
    return user


def extend(request: Request, db: Session, c: Credential) -> None:
    """Renew a web session once half its lifetime has passed.

    The middleware in main.py sends the cookie again, also for responses a
    route builds itself, so cookie and stored expiry never drift apart.
    """
    now = time.time()
    if c.api or c.expires - now > SESSION_SECONDS / 2:
        return
    c.expires = now + SESSION_SECONDS
    db.commit()
    request.state.renewed = request.cookies.get("session")


def session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        "session",
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE") == "1",
        max_age=SESSION_SECONDS,
    )


Viewer = Annotated[User, Depends(current)]


def writer(user: Viewer) -> User:
    if user.role == "reader":
        raise HTTPException(403)
    return user


Editor = Annotated[User, Depends(writer)]


def issue(db: Session, user: User, api: bool = False):
    token = secrets.token_urlsafe(32)
    db.add(
        Credential(
            user_id=user.id,
            digest=digest(token),
            api=api,
            expires=time.time() + (API_SECONDS if api else SESSION_SECONDS),
        )
    )
    db.commit()
    return token


def identity(user: User):
    return {"username": user.username, "role": user.role}


@router.get("/session")
def state(request: Request, db: DB):
    c = credential(request, db)
    user = db.get(User, c.user_id) if c else None
    return {
        "setup": db.scalar(select(User.id).limit(1)) is None,
        "user": identity(user) if user else None,
    }


def sign_in(db: Session, response: Response, user: User):
    session_cookie(response, issue(db, user))
    return identity(user)


@router.post("/setup")
def setup(body: Login, db: DB, response: Response):
    if db.scalar(select(User.id).limit(1)):
        raise HTTPException(409)
    user = User(
        username=body.username,
        password=hasher.hash(body.password),
        role="admin",
        founder=True,
    )
    db.add(user)
    db.flush()
    return sign_in(db, response, user)


FAILURES_PER_NAME = 10  # wrong passwords per user name and window
FAILURES_PER_CLIENT = 30  # wrong passwords per client address and window
FAILURE_WINDOW = 900.0  # seconds
# Unknown names are checked against this hash, so they take as long as known ones.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))


class Failures:
    """Recent failed sign-ins per key; the number of keys is capped."""

    KEYS = 4096

    def __init__(self) -> None:
        self.seen: dict[str, deque[float]] = {}
        self.lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        times = self.seen.get(key) or deque()
        while times and now - times[0] >= FAILURE_WINDOW:
            times.popleft()
        return times

    def reserve(self, keys: list[tuple[str, int]], now: float) -> float:
        """Count an attempt before checking it, or return the seconds to wait.

        Reserving first means parallel requests cannot all pass the limit
        while their slow password checks run. A successful attempt gives its
        slot back with release().
        """
        with self.lock:
            longest = 0.0
            for key, limit in keys:
                times = self._recent(key, now)
                if len(times) >= limit:
                    longest = max(longest, times[0] + FAILURE_WINDOW - now)
            if longest:
                return longest
            for key, _ in keys:
                times = self._recent(key, now)
                times.append(now)
                self.seen.pop(key, None)
                self.seen[key] = times
            while len(self.seen) > self.KEYS:
                self.seen.pop(next(iter(self.seen)))
            return 0.0

    def release(self, keys: list[str], now: float) -> None:
        with self.lock:
            for key in keys:
                times = self.seen.get(key)
                if times and now in times:
                    times.remove(now)

    def clear(self, key: str) -> None:
        with self.lock:
            self.seen.pop(key, None)


def throttle(keys: list[tuple[str, int]], now: float) -> None:
    wait = failures.reserve(keys, now)
    if wait:
        raise HTTPException(429, headers={"Retry-After": str(int(wait) + 1)})


failures = Failures()


def authenticate(body: Login, request: Request, db: DB) -> User:
    """Check a password; repeated failures per name or client answer 429.

    Behind a reverse proxy all clients share its address, which the client
    limit, set higher than the name limit, allows for.
    """
    now = time.monotonic()
    name = "name:" + body.username.casefold()
    client = "client:" + (request.client.host if request.client else "")
    throttle([(name, FAILURES_PER_NAME), (client, FAILURES_PER_CLIENT)], now)
    user = db.scalar(select(User).filter_by(username=body.username))
    try:
        if hasher.verify(user.password if user else DUMMY_HASH, body.password) and user:
            failures.clear(name)
            failures.release([client], now)
            return user
    except VerifyMismatchError:
        pass
    raise HTTPException(401)


@router.post("/logout")
def logout(request: Request, response: Response, db: DB, user: Viewer):
    request.state.renewed = None  # the cookie is deleted, not renewed
    db.delete(credential(request, db))
    db.commit()
    response.delete_cookie("session")
    return {"ok": True}


@router.post("/users", status_code=201)
def add_user(body: Account, user: Viewer, db: DB):
    if user.role != "admin":
        raise HTTPException(403)
    db.add(
        User(
            username=body.username, password=hasher.hash(body.password), role=body.role
        )
    )
    db.commit()
    return {"username": body.username}


def admin(user: Viewer) -> User:
    if user.role != "admin":
        raise HTTPException(403)
    return user


Admin = Annotated[User, Depends(admin)]


class Change(Input):
    role: Literal["admin", "user", "reader"] | None = None
    password: str | None = Field(default=None, min_length=10, max_length=256)


class Password(Input):
    current: str = Field(max_length=256)
    password: str = Field(min_length=10, max_length=256)


def listed(user: User):
    return {"id": user.id, **identity(user)}


def admins(db: Session) -> int:
    return db.scalar(select(func.count(User.id)).filter_by(role="admin")) or 0


def sign_out(db: Session, user_id: int, keep: Credential | None = None) -> None:
    """End every session and token of a user, except the one in use."""
    query = db.query(Credential).filter_by(user_id=user_id)
    if keep is not None:
        query = query.filter(Credential.id != keep.id)
    query.delete()


@router.get("/users")
def users(user: Admin, db: DB):
    return [listed(u) for u in db.scalars(select(User).order_by(User.id))]


# Serializes the last-admin check with the change it guards.
accounts_lock = threading.Lock()


@router.put("/users/{uid}")
def change_user(uid: int, body: Change, request: Request, user: Admin, db: DB):
    with accounts_lock:
        row = db.get(User, uid)
        if row is None:
            raise HTTPException(404)
        demoted = body.role and body.role != "admin" and row.role == "admin"
        if demoted and admins(db) < 2:
            raise HTTPException(409)
        if body.role:
            row.role = body.role
        if body.password:
            row.password = hasher.hash(body.password)
            # An admin setting their own password keeps this sign-in.
            own = credential(request, db) if row.id == user.id else None
            sign_out(db, row.id, keep=own)
        db.commit()
        return listed(row)


@router.delete("/users/{uid}", status_code=204)
def remove_user(uid: int, user: Admin, db: DB):
    with accounts_lock:
        row = db.get(User, uid)
        if row is None:
            raise HTTPException(404)
        if row.id == user.id or (row.role == "admin" and admins(db) < 2):
            raise HTTPException(409)
        # History keeps the entries; they no longer name the user.
        db.execute(update(Event).where(Event.user_id == uid).values(user_id=None))
        sign_out(db, uid)
        db.delete(row)
        db.commit()


@router.post("/account/password")
def own_password(body: Password, request: Request, user: Viewer, db: DB):
    # A stolen session must not allow guessing the password behind it.
    key = f"user:{user.id}"
    now = time.monotonic()
    throttle([(key, FAILURES_PER_NAME)], now)
    try:
        hasher.verify(user.password, body.current)
    except VerifyMismatchError:
        raise HTTPException(401) from None
    failures.clear(key)
    user.password = hasher.hash(body.password)
    sign_out(db, user.id, keep=credential(request, db))
    db.commit()
    return {"ok": True}


@router.post("/tokens")
def token(user: Viewer, db: DB):
    return {"token": issue(db, user, True)}


@router.delete("/tokens/current", status_code=204)
def revoke_current(request: Request, user: Viewer, db: DB):
    """An app that forgets its server ends the token it used, and only that."""
    c = credential(request, db)
    if c is None or not c.api:
        raise HTTPException(409)
    db.delete(c)
    db.commit()


@router.delete("/tokens")
def revoke(user: Viewer, db: DB):
    db.query(Credential).filter_by(user_id=user.id, api=True).delete()
    db.commit()
    return {"ok": True}


@router.post("/login")
def login(body: Login, request: Request, db: DB, response: Response):
    return sign_in(db, response, authenticate(body, request, db))


class Exchange(BaseModel):
    code: str


class MobileAccess(BaseModel):
    token: str
    username: str
    role: str


def access(db, user):
    return MobileAccess(
        token=issue(db, user, True), username=user.username, role=user.role
    )


@router.post("/mobile/login", response_model=MobileAccess)
def mobile_login(body: Login, request: Request, db: DB):
    return access(db, authenticate(body, request, db))


# One pending code per account. Restart, logout or a second request invalidates it.
pending: dict[int, tuple[str, float, str]] = {}
pair_lock = threading.Lock()


@router.post("/mobile/pair")
def pairing(request: Request, user: Viewer, db: DB):
    session = credential(request, db)
    if not session or session.api:
        raise HTTPException(403)
    code = secrets.token_urlsafe(32)
    with pair_lock:
        pending[user.id] = (digest(code), time.monotonic() + 120, session.digest)
    return {
        "code": code,
        "url": os.getenv("PUBLIC_URL") or str(request.base_url).rstrip("/"),
        "seconds": 120,
    }


@router.post("/mobile/exchange", response_model=MobileAccess)
def exchange(body: Exchange, db: DB):
    hashed = digest(body.code)
    with pair_lock:
        for uid, (key, until, session) in list(pending.items()):
            if until < time.monotonic():
                pending.pop(uid)
            elif secrets.compare_digest(key, hashed):
                pending.pop(uid)
                active = db.scalar(
                    select(Credential)
                    .filter_by(user_id=uid, digest=session)
                    .where(Credential.expires > time.time())
                )
                if active:
                    return access(db, db.get(User, uid))
    raise HTTPException(401)
