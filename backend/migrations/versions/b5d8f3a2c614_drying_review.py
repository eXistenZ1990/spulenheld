"""Exposure start per spool and never reused drying ids.

Revision ID: b5d8f3a2c614
Revises: a4c7e2d91f36
Create Date: 2026-12-19 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5d8f3a2c614"
down_revision: str | None = "a4c7e2d91f36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def dryings(autoincrement: bool) -> None:
    """Rebuild dryings on SQLite with or without AUTOINCREMENT.

    Nothing references dryings, so the rebuild is safe with foreign keys on.
    PostgreSQL sequences never reuse ids and need no change.
    """
    if op.get_bind().dialect.name != "sqlite":
        return
    with op.batch_alter_table(
        "dryings",
        recreate="always",
        table_kwargs={"sqlite_autoincrement": autoincrement},
    ):
        pass


def upgrade() -> None:
    # Empty: existing values were set before any sample and count from the tick.
    op.add_column("spools", sa.Column("exposed_from", sa.DateTime(), nullable=True))
    dryings(autoincrement=True)


def downgrade() -> None:
    dryings(autoincrement=False)
    if op.get_bind().dialect.name == "sqlite":
        # A batch rebuild would drop spools, which other tables reference
        # while foreign keys are on. SQLite 3.35+ drops columns directly.
        op.execute("ALTER TABLE spools DROP COLUMN exposed_from")
    else:
        op.drop_column("spools", "exposed_from")
