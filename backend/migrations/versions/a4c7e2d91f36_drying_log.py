"""Drying log, time in air and drying deadlines per material.

Revision ID: a4c7e2d91f36
Revises: d9b6e413fa20
Create Date: 2026-12-16 23:00:00.000000

"""

import datetime as dt
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4c7e2d91f36"
down_revision: str | None = "d9b6e413fa20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A copy, so later edits of app.drying do not change this migration.
DEFAULTS = {
    "PLA": 60,
    "PETG": 30,
    "PCTG": 30,
    "ABS": 30,
    "ASA": 30,
    "TPU": 10,
    "PA": 5,
    "PC": 5,
    "PVA": 3,
}


def as_date(value):
    if value is None or isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value)[:10])


def upgrade() -> None:
    dryings = op.create_table(
        "dryings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("spool_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("hours", sa.Float(), nullable=True),
        sa.Column("temp", sa.Integer(), nullable=True),
        sa.Column("dryer", sa.String(), server_default="", nullable=False),
        sa.Column("created", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["spool_id"], ["spools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dryings_spool_id", "dryings", ["spool_id"])
    limits = op.create_table(
        "drying_limits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("material", sa.String(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("material"),
    )
    op.create_table(
        "drying_clock",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tick", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "spools",
        sa.Column("exposed_hours", sa.Float(), server_default="0", nullable=False),
    )
    op.add_column(
        "locations",
        sa.Column("dry", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.bulk_insert(limits, [{"material": k, "days": v} for k, v in DEFAULTS.items()])
    # Start values: the time since max(opened, dried), as the old warning
    # counted, and one drying without details per known "dried" date.
    bind = op.get_bind()
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    spools = sa.table(
        "spools",
        sa.column("id", sa.Integer()),
        sa.column("exposed_hours", sa.Float()),
    )
    entries = []
    # Read all rows first: SQLite does not promise a stable cursor over a
    # table that is updated while it is read.
    rows = bind.execute(sa.text("SELECT id, opened, dried FROM spools")).all()
    for sid, opened, dried in rows:
        opened, dried = as_date(opened), as_date(dried)
        if dried:
            entries.append(
                {"spool_id": sid, "date": dried, "dryer": "", "created": now}
            )
        start = max(filter(None, (opened, dried)), default=None)
        if start is None:
            continue
        hours = (now - dt.datetime.combine(start, dt.time())).total_seconds() / 3600
        bind.execute(
            spools.update()
            .where(spools.c.id == sid)
            .values(exposed_hours=max(0.0, hours))
        )
    if entries:
        op.bulk_insert(dryings, entries)


def downgrade() -> None:
    op.drop_table("drying_clock")
    op.drop_table("drying_limits")
    op.drop_index("ix_dryings_spool_id", table_name="dryings")
    op.drop_table("dryings")
    if op.get_bind().dialect.name == "sqlite":
        # A batch rebuild would drop tables that others reference while
        # foreign keys are on. SQLite 3.35+ drops columns directly.
        op.execute("ALTER TABLE spools DROP COLUMN exposed_hours")
        op.execute("ALTER TABLE locations DROP COLUMN dry")
    else:
        op.drop_column("spools", "exposed_hours")
        op.drop_column("locations", "dry")
