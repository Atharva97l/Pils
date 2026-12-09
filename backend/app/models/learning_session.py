"""User-owned learning history records."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.learning_goal import LearningGoal as _LearningGoal  # noqa: F401


class LearningSession(Base):
    __tablename__ = "learning_sessions"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_learning_sessions_title_not_blank"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_learning_sessions_end_after_start"),
        CheckConstraint("source IN ('manual', 'PILS', 'chatgpt')", name="ck_learning_sessions_source"),
        CheckConstraint("summary IS NULL OR length(summary) <= 4000", name="ck_learning_sessions_summary_size"),
        CheckConstraint("notes IS NULL OR length(notes) <= 20000", name="ck_learning_sessions_notes_size"),
        Index("ix_learning_sessions_user_started", "user_id", "started_at"),
        Index("ix_learning_sessions_user_source_started", "user_id", "source", "started_at"),
        UniqueConstraint("user_id", "id", name="uq_learning_sessions_user_id_id"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_learning_sessions_user_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual", server_default="manual")
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
