"""Add user-owned learning history records.

Revision ID: 20261209_02
Revises: 20261209_01
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261209_02"
down_revision = "20261209_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_learning_sessions_title_not_blank"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_learning_sessions_end_after_start"),
        sa.CheckConstraint("source IN ('manual', 'PILS')", name="ck_learning_sessions_source"),
        sa.CheckConstraint("summary IS NULL OR length(summary) <= 4000", name="ck_learning_sessions_summary_size"),
        sa.CheckConstraint("notes IS NULL OR length(notes) <= 20000", name="ck_learning_sessions_notes_size"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_sessions_user_started", "learning_sessions", ["user_id", "started_at"])
    op.create_index(
        "ix_learning_sessions_user_source_started", "learning_sessions", ["user_id", "source", "started_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_learning_sessions_user_source_started", table_name="learning_sessions")
    op.drop_index("ix_learning_sessions_user_started", table_name="learning_sessions")
    op.drop_table("learning_sessions")
