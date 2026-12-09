"""Authenticated context-aware AI study assistant endpoint."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.llm.errors import LLMConfigurationError, LLMProviderError, LLMTimeoutError
from app.schemas.assistant import AssistantRequest, AssistantResponse
from app.services.assistant import respond

router = APIRouter(prefix="/api/assistant", tags=["AI study assistant"])
logger = logging.getLogger(__name__)


@router.post("/respond", response_model=AssistantResponse)
def assistant_respond(
    data: AssistantRequest,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AssistantResponse:
    try:
        return respond(db, user_id, data)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMTimeoutError as exc:
        logger.warning("Assistant provider timeout: exception_type=%s", type(exc).__name__)
        raise HTTPException(status_code=504, detail="The AI provider timed out. Please try again.") from exc
    except LLMProviderError as exc:
        logger.warning("Assistant provider failure: exception_type=%s", type(exc).__name__)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
