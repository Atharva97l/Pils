"""Add PILS Companion OAuth and evidence-backed knowledge capture.

Revision ID: 20261209_03
Revises: 20261209_02
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261209_03"
down_revision = "20261209_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Extend, never replace, the existing learning history table.
    op.drop_constraint("ck_learning_sessions_source", "learning_sessions", type_="check")
    op.create_check_constraint(
        "ck_learning_sessions_source", "learning_sessions", "source IN ('manual', 'PILS', 'chatgpt')"
    )
    op.add_column("learning_sessions", sa.Column("idempotency_key", sa.String(length=64), nullable=True))
    op.add_column("learning_sessions", sa.Column("idempotency_payload_hash", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_learning_sessions_user_id_id", "learning_sessions", ["user_id", "id"])
    op.create_unique_constraint(
        "uq_learning_sessions_user_idempotency", "learning_sessions", ["user_id", "idempotency_key"]
    )

    op.create_table(
        "learner_knowledge_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("proficiency_level", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("evidence_type", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("source_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "proficiency_level IN ('not_assessed', 'exposure', 'beginner', 'developing', 'proficient', 'advanced')",
            name="ck_knowledge_observations_level",
        ),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_knowledge_observations_confidence"),
        sa.CheckConstraint(
            "evidence_type IN ('introduced_by_assistant', 'discussed_by_learner', "
            "'learner_explained_independently', 'learner_solved_independently')",
            name="ck_knowledge_observations_evidence_type",
        ),
        sa.CheckConstraint("source IN ('chatgpt', 'user')", name="ck_knowledge_observations_source"),
        sa.CheckConstraint("length(trim(topic)) > 0", name="ck_knowledge_observations_topic_not_blank"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["user_id", "source_session_id"],
            ["learning_sessions.user_id", "learning_sessions.id"],
            name="fk_knowledge_observations_session_owner",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_knowledge_observations_user_topic_time", "learner_knowledge_observations", ["user_id", "topic", "observed_at"])
    op.create_index("ix_knowledge_observations_user_time", "learner_knowledge_observations", ["user_id", "observed_at"])
    op.create_index("ix_knowledge_observations_user_session", "learner_knowledge_observations", ["user_id", "source_session_id"])

    op.create_table(
        "companion_oauth_clients",
        sa.Column("client_id", sa.String(length=200), nullable=False),
        sa.Column("client_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("client_id"),
    )
    op.create_table(
        "companion_authorization_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", sa.String(length=200), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("redirect_uri_provided_explicitly", sa.Boolean(), nullable=False),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_companion_auth_requests_expiry", "companion_authorization_requests", ["expires_at"])
    op.create_table(
        "companion_authorization_codes",
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("client_id", sa.String(length=200), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("redirect_uri_provided_explicitly", sa.Boolean(), nullable=False),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("code_hash"),
    )
    op.create_index("ix_companion_auth_codes_expiry", "companion_authorization_codes", ["expires_at"])
    op.create_index("ix_companion_auth_codes_user", "companion_authorization_codes", ["user_id"])
    op.create_table(
        "companion_oauth_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_type", sa.String(length=10), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", sa.String(length=200), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("token_type IN ('access', 'refresh')", name="ck_companion_oauth_token_type"),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_companion_oauth_tokens_user_session", "companion_oauth_tokens", ["user_id", "session_id"])
    op.create_index("ix_companion_oauth_tokens_user_used", "companion_oauth_tokens", ["user_id", "last_used_at"])
    op.create_index("ix_companion_oauth_tokens_expiry", "companion_oauth_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_companion_oauth_tokens_expiry", table_name="companion_oauth_tokens")
    op.drop_index("ix_companion_oauth_tokens_user_used", table_name="companion_oauth_tokens")
    op.drop_index("ix_companion_oauth_tokens_user_session", table_name="companion_oauth_tokens")
    op.drop_table("companion_oauth_tokens")
    op.drop_index("ix_companion_auth_codes_user", table_name="companion_authorization_codes")
    op.drop_index("ix_companion_auth_codes_expiry", table_name="companion_authorization_codes")
    op.drop_table("companion_authorization_codes")
    op.drop_index("ix_companion_auth_requests_expiry", table_name="companion_authorization_requests")
    op.drop_table("companion_authorization_requests")
    op.drop_table("companion_oauth_clients")
    op.drop_index("ix_knowledge_observations_user_session", table_name="learner_knowledge_observations")
    op.drop_index("ix_knowledge_observations_user_time", table_name="learner_knowledge_observations")
    op.drop_index("ix_knowledge_observations_user_topic_time", table_name="learner_knowledge_observations")
    op.drop_table("learner_knowledge_observations")
    op.drop_constraint("uq_learning_sessions_user_idempotency", "learning_sessions", type_="unique")
    op.drop_constraint("uq_learning_sessions_user_id_id", "learning_sessions", type_="unique")
    op.drop_column("learning_sessions", "idempotency_payload_hash")
    op.drop_column("learning_sessions", "idempotency_key")
    op.drop_constraint("ck_learning_sessions_source", "learning_sessions", type_="check")
    op.create_check_constraint("ck_learning_sessions_source", "learning_sessions", "source IN ('manual', 'PILS')")
