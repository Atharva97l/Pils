"""PILS Companion connection status and OAuth consent endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.schemas.companion import CompanionStatus
from app.services.companion_oauth import (
    approve_authorization,
    authorization_request_info,
    companion_status,
    deny_authorization,
    revoke_user_tokens,
)

router = APIRouter(prefix="/api/companion", tags=["PILS Companion"])


class OAuthApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


@router.get("/status", response_model=CompanionStatus)
def get_status(user_id: UUID = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return companion_status(db, user_id)


@router.get("/oauth/requests/{request_id}")
def get_authorization_request(
    request_id: UUID,
    _user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # Requiring a signed-in PILS account prevents the public consent details endpoint
    # from becoming an unauthenticated client-registration information oracle.
    return authorization_request_info(db, request_id)


@router.post("/oauth/approve")
def post_approval(
    request: OAuthApproval,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    return {"redirect_url": approve_authorization(db, request.request_id, user_id)}


@router.get("/oauth/deny")
def get_denial(request_id: UUID, db: Session = Depends(get_db)):
    return RedirectResponse(deny_authorization(db, request_id), status_code=303)


@router.delete("/connection", status_code=204)
def revoke_connection(user_id: UUID = Depends(get_current_user_id), db: Session = Depends(get_db)) -> None:
    revoke_user_tokens(db, user_id)
