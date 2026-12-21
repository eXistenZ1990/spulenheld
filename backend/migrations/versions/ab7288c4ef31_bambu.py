"""Bambu offers and per-product watches."""

import sqlalchemy as sa
from alembic import op

revision = "ab7288c4ef31"
down_revision = "863aad7bd432"


def upgrade():
    op.create_table(
        "shop_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("offers", sa.JSON(), nullable=False),
        sa.Column("checked", sa.DateTime(), nullable=False),
        sa.Column("errors", sa.Integer(), nullable=False),
    )
    op.add_column("products", sa.Column("bambu_sku", sa.String(), nullable=True))
    op.add_column("products", sa.Column("bambu_target", sa.Integer(), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "bambu_restock", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade():
    for field in ("bambu_sku", "bambu_target", "bambu_restock"):
        op.drop_column("products", field)
    op.drop_table("shop_cache")
