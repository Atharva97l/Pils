"""Authenticated learning history API."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.schemas.learning_session import (
    LearningSessionCreate,
    LearningSessionPage,
    LearningSessionPatch,
    LearningSessionRead,
)
from app.services import learning_history

router = APIRouter(prefix="/api/learning/sessions", tags=["learning history"])


@router.post("", response_model=LearningSessionRead, status_code=status.HTTP_201_CREATED)
def create_learning_session(
    data: LearningSessionCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearningSessionRead:
    return learning_history.create_session(db, user_id, data)


@router.get("", response_model=LearningSessionPage)
def list_learning_sessions(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearningSessionPage:
    items, has_more = learning_history.list_sessions(db, user_id, limit=limit, offset=offset)
    return LearningSessionPage(items=items, limit=limit, offset=offset, has_more=has_more)


@router.get("/{session_id}", response_model=LearningSessionRead)
def get_learning_session(
    session_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearningSessionRead:
    item = learning_history.get_session(db, user_id, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Learning session not found")
    return item


@router.patch("/{session_id}", response_model=LearningSessionRead)
def patch_learning_session(
    session_id: UUID,
    data: LearningSessionPatch,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearningSessionRead:
    item = learning_history.get_session(db, user_id, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Learning session not found")
    return learning_history.update_session(db, item, data)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_learning_session(
    session_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    item = learning_history.get_session(db, user_id, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Learning session not found")
    learning_history.delete_session(db, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
