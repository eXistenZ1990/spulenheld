"""Indexed operation id of app edits.

Revision ID: d2b7f4e8a931
Revises: c7e3a9f1d250
Create Date: 2026-12-20 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2b7f4e8a931"
down_revision: str | None = "c7e3a9f1d250"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.add_column(sa.Column("operation", sa.String(), nullable=True))
        batch.create_index("ix_events_operation", ["operation"])
    events = sa.table(
        "events",
        sa.column("source", sa.String()),
        sa.column("data", sa.JSON()),
        sa.column("operation", sa.String()),
    )
    op.execute(
        events.update()
        .where(events.c.source == "mobile")
        .values(operation=events.c.data["operation"].as_string())
    )


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.drop_index("ix_events_operation")
        batch.drop_column("operation")
