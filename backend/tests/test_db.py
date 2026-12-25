import pytest
from sqlalchemy import text

from app.db import SQLITE_WAIT_SECONDS, engine


def test_sqlite_connections_wait_for_a_busy_writer():
    if engine.dialect.name != "sqlite":
        pytest.skip("only SQLite locks the whole database")
    with engine.connect() as connection:
        waited = connection.execute(text("PRAGMA busy_timeout")).scalar()
    assert waited == SQLITE_WAIT_SECONDS * 1000
