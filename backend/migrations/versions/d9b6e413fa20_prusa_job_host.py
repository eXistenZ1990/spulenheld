"""Scope PrusaLink job IDs to the printer address."""

import sqlalchemy as sa
from alembic import op

revision = "d9b6e413fa20"
down_revision = "c2f7a9d4e518"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("prusa_host", sa.String(), nullable=True))
    op.execute(
        "UPDATE jobs SET prusa_host = (SELECT lower(host) FROM printers "
        "WHERE printers.id = jobs.printer_id) WHERE printer_id IN "
        "(SELECT id FROM printers WHERE connection = 'prusalink')"
    )


def downgrade() -> None:
    op.drop_column("jobs", "prusa_host")
