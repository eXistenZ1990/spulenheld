"""Never reuse ids of brands, products and locations on SQLite.

Revision ID: c7e3a9f1d250
Revises: b5d8f3a2c614
Create Date: 2026-12-20 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7e3a9f1d250"
down_revision: str | None = "b5d8f3a2c614"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Ids deleted before this revision may already have been reused; the
    # floor starts at the highest id in use.
    floors = op.create_table(
        "id_floors",
        sa.Column("name", sa.String(), primary_key=True),
        sa.Column("value", sa.Integer(), nullable=False),
    )
    bind = op.get_bind()
    rows = []
    for table in ("brands", "products", "locations"):
        top = bind.execute(sa.text(f"SELECT max(id) FROM {table}")).scalar()
        if top:
            rows.append({"name": table, "value": top})
    if rows:
        op.bulk_insert(floors, rows)


def downgrade() -> None:
    op.drop_table("id_floors")
