"""Name of the own empty spool a spool's tare was taken from."""

import sqlalchemy as sa
from alembic import op

revision = "d4a81c5e7f20"
down_revision = "b2f6d8e1a937"


def upgrade():
    op.add_column(
        "spools",
        sa.Column("empty_spool", sa.String(), server_default="", nullable=False),
    )


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        # A batch rebuild would drop a table that others reference while
        # foreign keys are on. SQLite 3.35+ drops columns directly.
        op.execute("ALTER TABLE spools DROP COLUMN empty_spool")
    else:
        op.drop_column("spools", "empty_spool")
