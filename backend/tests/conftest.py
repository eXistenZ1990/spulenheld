# Share the API client fixture from test_api with other test modules.
import sqlite3

import pytest
from argon2 import PasswordHasher
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app import auth
from tests.test_api import client  # noqa: F401

CHEAP_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


@event.listens_for(Engine, "connect")
def skip_durability(connection, record):
    """Test databases are thrown away, so nothing has to reach the disk."""
    if isinstance(connection, sqlite3.Connection):
        connection.execute("PRAGMA synchronous=OFF")
        connection.execute("PRAGMA journal_mode=MEMORY")


@pytest.fixture(autouse=True)
def cheap_passwords(monkeypatch):
    """Hashing is slow on purpose; tests sign in hundreds of times."""
    monkeypatch.setattr(auth, "hasher", CHEAP_HASHER)


@pytest.fixture(autouse=True)
def fresh_sign_in_failures(monkeypatch):
    """Every test starts without failed sign-ins of earlier tests."""
    monkeypatch.setattr(auth, "failures", auth.Failures())
