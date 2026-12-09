"""Owner-scoped persistence operations for learning history."""

from datetime import datetime, time, timezone
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.learning_session import LearningSession
from app.schemas.learning_session import LearningSessionCreate, LearningSessionPatch
from app.models.learner_knowledge_observation import LearnerKnowledgeObservation
from app.schemas.companion import SaveLearningSummaryInput, SaveLearningSummaryResult


def list_sessions(db: Session, user_id: UUID, *, limit: int, offset: int = 0) -> tuple[list[LearningSession], bool]:
    rows = list(db.scalars(
        select(LearningSession)
        .where(LearningSession.user_id == user_id)
        .order_by(LearningSession.started_at.desc(), LearningSession.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ))
    return rows[:limit], len(rows) > limit


def get_session(db: Session, user_id: UUID, session_id: UUID) -> LearningSession | None:
    return db.scalar(select(LearningSession).where(
        LearningSession.id == session_id, LearningSession.user_id == user_id
    ))


def create_session(db: Session, user_id: UUID, data: LearningSessionCreate) -> LearningSession:
    item = LearningSession(user_id=user_id, source="manual", **data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def save_companion_summary(
    db: Session, user_id: UUID, data: SaveLearningSummaryInput
) -> SaveLearningSummaryResult:
    """Persist one ChatGPT summary and its evidence observations idempotently."""
    structured = data.model_dump(mode="json", exclude={"idempotency_key", "summary"})
    payload = {"title": data.title, "session_date": data.session_date.isoformat(), "summary": data.summary, **structured}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    payload_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    requested_key = data.idempotency_key or payload_hash
    key_hash = hashlib.sha256(requested_key.encode("utf-8")).hexdigest()

    existing = db.scalar(select(LearningSession).where(
        LearningSession.user_id == user_id,
        LearningSession.idempotency_key == key_hash,
    ))
    if existing is not None:
        if existing.idempotency_payload_hash != payload_hash:
            raise HTTPException(status_code=409, detail="This idempotency key was already used for different learning content")
        count = db.scalar(select(func.count()).select_from(LearnerKnowledgeObservation).where(
            LearnerKnowledgeObservation.user_id == user_id,
            LearnerKnowledgeObservation.source_session_id == existing.id,
        )) or 0
        return SaveLearningSummaryResult(
            session_id=existing.id, title=existing.title,
            topics=data.topics_studied or data.concepts_introduced,
            observations_saved=count, duplicate=True,
        )

    session = LearningSession(
        user_id=user_id,
        title=data.title,
        started_at=datetime.combine(data.session_date, time.min, tzinfo=timezone.utc),
        summary=data.summary,
        notes=json.dumps(structured, ensure_ascii=False, separators=(",", ":")),
        source="chatgpt",
        idempotency_key=key_hash,
        idempotency_payload_hash=payload_hash,
    )
    db.add(session)
    try:
        db.flush()
        observations = [LearnerKnowledgeObservation(
            user_id=user_id,
            topic=estimate.topic,
            proficiency_level=estimate.estimated_level,
            confidence=estimate.confidence,
            evidence=estimate.evidence,
            evidence_type=estimate.evidence_type,
            source="chatgpt",
            source_session_id=session.id,
            observed_at=datetime.combine(data.session_date, time.min, tzinfo=timezone.utc),
        ) for estimate in data.proficiency_estimates]
        db.add_all(observations)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(LearningSession).where(
            LearningSession.user_id == user_id,
            LearningSession.idempotency_key == key_hash,
        ))
        if existing is None or existing.idempotency_payload_hash != payload_hash:
            raise HTTPException(status_code=409, detail="This learning summary could not be saved with the provided idempotency key")
        return SaveLearningSummaryResult(
            session_id=existing.id, title=existing.title,
            topics=data.topics_studied or data.concepts_introduced,
            observations_saved=len(data.proficiency_estimates), duplicate=True,
        )
    db.refresh(session)
    return SaveLearningSummaryResult(
        session_id=session.id,
        title=session.title,
        topics=data.topics_studied or data.concepts_introduced,
        observations_saved=len(observations),
        duplicate=False,
    )


def update_session(db: Session, item: LearningSession, data: LearningSessionPatch) -> LearningSession:
    values = data.model_dump(exclude_unset=True)
    started_at = values.get("started_at", item.started_at)
    ended_at = values.get("ended_at", item.ended_at)
    if ended_at is not None and ended_at < started_at:
        raise HTTPException(status_code=422, detail="ended_at must be at or after started_at")
    for field, value in values.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


def delete_session(db: Session, item: LearningSession) -> None:
    db.delete(item)
    db.commit()
