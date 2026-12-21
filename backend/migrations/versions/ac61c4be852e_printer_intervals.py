"""Store per-printer purchase date, hour meter and service intervals."""

import sqlalchemy as sa
from alembic import op

revision = "ac61c4be852e"
down_revision = "f5e72bd391ac"


def upgrade() -> None:
    op.add_column("printers", sa.Column("purchased", sa.Date()))
    op.add_column("printers", sa.Column("meter_hours", sa.Float()))
    op.add_column("printers", sa.Column("meter_at", sa.DateTime()))
    op.add_column(
        "printers",
        sa.Column("service_days", sa.Integer(), nullable=False, server_default="180"),
    )
    op.add_column(
        "printers",
        sa.Column("service_hours", sa.Integer(), nullable=False, server_default="500"),
    )


def downgrade() -> None:
    for name in (
        "service_hours",
        "service_days",
        "meter_at",
        "meter_hours",
        "purchased",
    ):
        op.drop_column("printers", name)
