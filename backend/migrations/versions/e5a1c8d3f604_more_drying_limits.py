"""Drying deadlines for PPA, Nylon, BVOH, PVB, TPE and PEBA.

Revision ID: e5a1c8d3f604
Revises: d2b7f4e8a931
Create Date: 2026-12-20 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5a1c8d3f604"
down_revision: str | None = "d2b7f4e8a931"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADDED = {"PPA": 5, "NYLON": 5, "BVOH": 3, "PVB": 14, "TPE": 10, "PEBA": 10}


def upgrade() -> None:
    # Materials an admin already entered keep their own deadline.
    bind = op.get_bind()
    present = {
        row[0].upper()
        for row in bind.execute(sa.text("SELECT material FROM drying_limits"))
    }
    limits = sa.table(
        "drying_limits", sa.column("material", sa.String()), sa.column("days", sa.Integer())
    )
    rows = [{"material": k, "days": v} for k, v in ADDED.items() if k not in present]
    if rows:
        op.bulk_insert(limits, rows)


def downgrade() -> None:
    # Only the shipped values; deadlines an admin changed stay.
    for material, days in ADDED.items():
        op.execute(
            sa.text("DELETE FROM drying_limits WHERE material = :m AND days = :d").bindparams(
                m=material, d=days
            )
        )
