"""Store deterministic insight identity, evidence and resolution."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ai_insights", sa.Column("condition_key", sa.String(200)))
    op.add_column("ai_insights", sa.Column("calculation", sa.Text()))
    op.add_column("ai_insights", sa.Column("resolved_at", sa.DateTime(timezone=True)))
    op.add_column("ai_insights", sa.Column("applied_at", sa.DateTime(timezone=True)))
    op.create_index("uq_ai_insights_user_condition", "ai_insights", ["user_id", "condition_key"], unique=True)


def downgrade():
    op.drop_index("uq_ai_insights_user_condition", table_name="ai_insights")
    for column in ("applied_at", "resolved_at", "calculation", "condition_key"):
        op.drop_column("ai_insights", column)
