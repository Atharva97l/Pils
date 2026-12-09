"""Owner-scoped reads for append-only knowledge evidence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learner_knowledge_observation import LearnerKnowledgeObservation


def list_observations(db: Session, user_id: UUID, *, limit: int = 30) -> list[LearnerKnowledgeObservation]:
    return list(db.scalars(
        select(LearnerKnowledgeObservation)
        .where(LearnerKnowledgeObservation.user_id == user_id)
        .order_by(LearnerKnowledgeObservation.observed_at.desc(), LearnerKnowledgeObservation.id.desc())
        .limit(min(max(limit, 0), 50))
    ))
