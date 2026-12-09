"""Learner-owned profile API."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user_id
from app.database.connection import get_db
from app.models.learner_profile import DEFAULT_PREFERENCES
from app.schemas.learner_profile import (
    LearnerPreferences,
    LearnerProfilePatch,
    LearnerProfilePut,
    LearnerProfileRead,
)
from app.services import learner_profiles

router = APIRouter(prefix="/api/learner", tags=["learner profile"])


@router.get("/profile", response_model=LearnerProfileRead)
def get_learner_profile(
    user_id: UUID = Depends(get_current_user_id), db: Session = Depends(get_db)
) -> LearnerProfileRead:
    profile = learner_profiles.get_profile(db, user_id)
    if profile is not None:
        return profile
    return LearnerProfileRead(
        user_id=user_id,
        background=None,
        experience_level=None,
        preferences=LearnerPreferences.model_validate(DEFAULT_PREFERENCES),
        created_at=None,
        updated_at=None,
    )


@router.put("/profile", response_model=LearnerProfileRead)
def put_learner_profile(
    data: LearnerProfilePut,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearnerProfileRead:
    return learner_profiles.put_profile(db, user_id, data)


@router.patch("/profile", response_model=LearnerProfileRead)
def patch_learner_profile(
    data: LearnerProfilePatch,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> LearnerProfileRead:
    return learner_profiles.patch_profile(db, user_id, data)
