"""Persist simulated cart approval links and selection preferences."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "smart_cart_items", sa.Column("use_best_equivalent", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_table(
        "smart_cart_approvals",
        sa.Column("cart_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("invoice", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("cart_id", name="pk_smart_cart_approvals"),
        sa.UniqueConstraint("transaction_id", name="uq_smart_cart_approvals_transaction_id"),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["smart_cart_orders.id"], ondelete="RESTRICT",
            name="fk_smart_cart_approvals_cart_id_smart_cart_orders",
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"], ["transactions.id"], ondelete="RESTRICT",
            name="fk_smart_cart_approvals_transaction_id_transactions",
        ),
    )


def downgrade():
    op.drop_table("smart_cart_approvals")
    op.drop_column("smart_cart_items", "use_best_equivalent")
