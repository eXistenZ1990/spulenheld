"""Keep shopping-only Bambu variants outside the inventory."""

import sqlalchemy as sa
from alembic import op

revision = "c18677e91d22"
down_revision = "ab7288c4ef31"


def upgrade():
    op.create_table(
        "shop_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sku", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("shop_items")
