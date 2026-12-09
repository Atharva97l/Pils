"""Append-only, evidence-backed learner knowledge observations."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.learning_session import LearningSession as _LearningSession  # noqa: F401


class LearnerKnowledgeObservation(Base):
    __tablename__ = "learner_knowledge_observations"
    __table_args__ = (
        CheckConstraint(
            "proficiency_level IN ('not_assessed', 'exposure', 'beginner', 'developing', 'proficient', 'advanced')",
            name="ck_knowledge_observations_level",
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_knowledge_observations_confidence"),
        CheckConstraint(
            "evidence_type IN ('introduced_by_assistant', 'discussed_by_learner', "
            "'learner_explained_independently', 'learner_solved_independently')",
            name="ck_knowledge_observations_evidence_type",
        ),
        CheckConstraint("source IN ('chatgpt', 'user')", name="ck_knowledge_observations_source"),
        CheckConstraint("length(trim(topic)) > 0", name="ck_knowledge_observations_topic_not_blank"),
        ForeignKeyConstraint(
            ["user_id", "source_session_id"],
            ["learning_sessions.user_id", "learning_sessions.id"],
            name="fk_knowledge_observations_session_owner",
            ondelete="CASCADE",
        ),
        Index("ix_knowledge_observations_user_topic_time", "user_id", "topic", "observed_at"),
        Index("ix_knowledge_observations_user_time", "user_id", "observed_at"),
        Index("ix_knowledge_observations_user_session", "user_id", "source_session_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    proficiency_level: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[float] = mapped_column(nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
