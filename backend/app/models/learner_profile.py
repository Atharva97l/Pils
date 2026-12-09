"""One user-owned learner profile."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

# Reuse the existing registration of Supabase's externally managed auth.users
# table so this model's FK can be resolved during SQLAlchemy flushes.
from app.models.learning_goal import LearningGoal as _LearningGoal  # noqa: E402,F401


DEFAULT_PREFERENCES = {
    "explanation_depth": None,
    "learning_pace": None,
    "content_formats": [],
}


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"
    __table_args__ = (
        CheckConstraint(
            "experience_level IS NULL OR experience_level IN ('beginner', 'intermediate', 'advanced')",
            name="ck_learner_profiles_experience_level",
        ),
        CheckConstraint(
            "jsonb_typeof(preferences) = 'object' "
            "AND preferences ?& ARRAY['explanation_depth', 'learning_pace', 'content_formats'] "
            "AND (preferences - ARRAY['explanation_depth', 'learning_pace', 'content_formats']) = '{}'::jsonb "
            "AND (preferences->>'explanation_depth' IS NULL OR preferences->>'explanation_depth' IN ('brief', 'balanced', 'detailed')) "
            "AND (preferences->>'learning_pace' IS NULL OR preferences->>'learning_pace' IN ('relaxed', 'steady', 'intensive')) "
            "AND jsonb_typeof(preferences->'content_formats') = 'array' "
            "AND jsonb_array_length(preferences->'content_formats') <= 5",
            name="ck_learner_profiles_preferences_shape",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("auth.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    background: Mapped[str | None] = mapped_column(Text, nullable=True)
    experience_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    preferences: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: dict(DEFAULT_PREFERENCES),
        server_default=text("'{\"explanation_depth\": null, \"learning_pace\": null, \"content_formats\": []}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
