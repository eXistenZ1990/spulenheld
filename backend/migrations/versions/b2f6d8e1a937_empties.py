"""Named empty spools with their weight, such as self-printed ones."""

import sqlalchemy as sa
from alembic import op

revision = "b2f6d8e1a937"
down_revision = "ee7a60bf91da"


def upgrade():
    op.create_table(
        "empties",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("tare", sa.Float(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sqlite_autoincrement=True,
    )


def downgrade():
    op.drop_table("empties")
