"""Create one validated learner profile per Supabase user.

Revision ID: 20261209_01
Revises: 20261208_01
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261209_01"
down_revision = "20261208_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learner_profiles",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("background", sa.Text(), nullable=True),
        sa.Column("experience_level", sa.String(length=20), nullable=True),
        sa.Column(
            "preferences",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(
                "'{\"explanation_depth\": null, \"learning_pace\": null, \"content_formats\": []}'::jsonb"
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "experience_level IS NULL OR experience_level IN ('beginner', 'intermediate', 'advanced')",
            name="ck_learner_profiles_experience_level",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(preferences) = 'object' "
            "AND preferences ?& ARRAY['explanation_depth', 'learning_pace', 'content_formats'] "
            "AND (preferences - ARRAY['explanation_depth', 'learning_pace', 'content_formats']) = '{}'::jsonb "
            "AND (preferences->>'explanation_depth' IS NULL OR preferences->>'explanation_depth' IN ('brief', 'balanced', 'detailed')) "
            "AND (preferences->>'learning_pace' IS NULL OR preferences->>'learning_pace' IN ('relaxed', 'steady', 'intensive')) "
            "AND jsonb_typeof(preferences->'content_formats') = 'array' "
            "AND jsonb_array_length(preferences->'content_formats') <= 5",
            name="ck_learner_profiles_preferences_shape",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("learner_profiles")
