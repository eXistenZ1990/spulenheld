import hashlib
import os
import secrets
import threading
import time
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from .db import database
from .models import Credential, User
from .schemas import Account, Login

router = APIRouter()
DB = Annotated[Session, Depends(database)]
hasher = PasswordHasher()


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
    return user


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
            expires=time.time() + (31536000 if api else 86400),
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
    response.set_cookie(
        "session",
        issue(db, user),
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE") == "1",
        max_age=86400,
    )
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


def authenticate(body: Login, db: DB) -> User:
    user = db.scalar(select(User).filter_by(username=body.username))
    try:
        if user and hasher.verify(user.password, body.password):
            return user
    except VerifyMismatchError:
        pass
    raise HTTPException(401)


@router.post("/logout")
def logout(request: Request, response: Response, db: DB, user: Viewer):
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


@router.post("/tokens")
def token(user: Viewer, db: DB):
    return {"token": issue(db, user, True)}


@router.delete("/tokens")
def revoke(user: Viewer, db: DB):
    db.query(Credential).filter_by(user_id=user.id, api=True).delete()
    db.commit()
    return {"ok": True}


@router.post("/login")
def login(body: Login, db: DB, response: Response):
    return sign_in(db, response, authenticate(body, db))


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
def mobile_login(body: Login, db: DB):
    return access(db, authenticate(body, db))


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
