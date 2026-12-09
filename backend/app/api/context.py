"""Authenticated learner context retrieval API."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.schemas.context import ContextPacket, ContextRetrieveRequest
from app.services.context import retrieve_context

router = APIRouter(prefix="/api/context", tags=["learner context"])


@router.post("/retrieve", response_model=ContextPacket)
def get_context(
    data: ContextRetrieveRequest,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> ContextPacket:
    return retrieve_context(db, user_id, data)
