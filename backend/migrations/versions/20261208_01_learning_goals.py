"""Create user-owned learning goals.

Revision ID: 20261208_01
Revises:
Create Date: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261208_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_learning_goals_title_not_blank"),
        sa.CheckConstraint("status IN ('active', 'completed', 'paused')", name="ck_learning_goals_status"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_goals_user_created", "learning_goals", ["user_id", "created_at"])
    op.create_index("ix_learning_goals_user_status", "learning_goals", ["user_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_learning_goals_user_status", table_name="learning_goals")
    op.drop_index("ix_learning_goals_user_created", table_name="learning_goals")
    op.drop_table("learning_goals")
