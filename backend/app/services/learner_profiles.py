"""Owner-scoped learner profile persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learner_profile import DEFAULT_PREFERENCES, LearnerProfile
from app.schemas.learner_profile import LearnerProfilePatch, LearnerProfilePut


def get_profile(db: Session, user_id: UUID) -> LearnerProfile | None:
    return db.scalar(select(LearnerProfile).where(LearnerProfile.user_id == user_id))


def put_profile(db: Session, user_id: UUID, data: LearnerProfilePut) -> LearnerProfile:
    profile = get_profile(db, user_id)
    values = data.model_dump(mode="json")
    if profile is None:
        profile = LearnerProfile(user_id=user_id, **values)
        db.add(profile)
    else:
        for field, value in values.items():
            setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


def patch_profile(db: Session, user_id: UUID, data: LearnerProfilePatch) -> LearnerProfile:
    profile = get_profile(db, user_id)
    if profile is None:
        profile = LearnerProfile(user_id=user_id, preferences=dict(DEFAULT_PREFERENCES))
        db.add(profile)

    values = data.model_dump(exclude_unset=True, mode="json")
    preference_values = values.pop("preferences", None)
    for field, value in values.items():
        setattr(profile, field, value)
    if preference_values is not None:
        profile.preferences = {**(profile.preferences or DEFAULT_PREFERENCES), **preference_values}

    db.commit()
    db.refresh(profile)
    return profile
