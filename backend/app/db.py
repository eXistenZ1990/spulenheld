import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

url = os.getenv("DATABASE_URL", "sqlite:///./spulenheld.db").replace(
    "postgresql://", "postgresql+psycopg://", 1
)
engine = create_engine(url, pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def enable_fk(conn, record):
        conn.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


def database():
    with Session(engine, expire_on_commit=False) as session:
        yield session
