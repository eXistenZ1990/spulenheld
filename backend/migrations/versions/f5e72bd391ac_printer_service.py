"""Track printer registration and last maintenance in UTC."""

import sqlalchemy as sa
from alembic import op

revision = "f5e72bd391ac"
down_revision = "e5a1c8d3f604"


def upgrade() -> None:
    # SQLite requires a constant default when adding a non-null column.
    from datetime import UTC, datetime

    now = datetime.now(UTC).replace(tzinfo=None).isoformat(" ")
    op.add_column(
        "printers",
        sa.Column("registered_at", sa.DateTime(), nullable=False, server_default=now),
    )
    op.add_column("printers", sa.Column("serviced_at", sa.DateTime()))


def downgrade() -> None:
    op.drop_column("printers", "serviced_at")
    op.drop_column("printers", "registered_at")
