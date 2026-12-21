"""Keep individual printer services, including the previous confirmation."""

from datetime import UTC

import sqlalchemy as sa
from alembic import op

revision = "bc70f318492e"
down_revision = "ac61c4be852e"


def upgrade() -> None:
    log = op.create_table(
        "printer_services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "printer_id",
            sa.Integer(),
            sa.ForeignKey("printers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("performed", sa.Date(), nullable=False),
        sa.Column("hours", sa.Float()),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "ix_printer_services_printer_id", "printer_services", ["printer_id"]
    )
    printers = sa.table(
        "printers",
        sa.column("id", sa.Integer()),
        sa.column("serviced_at", sa.DateTime()),
    )
    db = op.get_bind()
    for pid, stamp in db.execute(
        sa.select(printers).where(printers.c.serviced_at.is_not(None))
    ):
        db.execute(
            log.insert().values(
                printer_id=pid,
                performed=stamp.replace(tzinfo=UTC).astimezone().date(),
                confirmed_at=stamp,
                notes="",
            )
        )


def downgrade() -> None:
    op.drop_table("printer_services")
