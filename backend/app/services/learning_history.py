"""Owner-scoped persistence operations for learning history."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_session import LearningSession
from app.schemas.learning_session import LearningSessionCreate, LearningSessionPatch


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
