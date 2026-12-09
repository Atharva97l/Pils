"""Assemble a bounded, provenance-bearing context for one authenticated learner."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.learner_profile import LearnerProfile
from app.schemas.context import (
    ContextMetadata,
    ContextPacket,
    ContextRetrieveRequest,
    ContextSource,
    GoalContext,
    LearningContext,
    ProfileContext,
)
from app.services import learning_goals, learning_history, learner_profiles

MAX_PACKET_CHARACTERS = 16000
MAX_PROFILE_BACKGROUND = 1000
MAX_GOALS = 10
MAX_GOAL_DESCRIPTION = 350
MAX_SESSION_SUMMARY = 350
MAX_SESSION_NOTES = 350


def _clip(value: str | None, limit: int, label: str, omitted: list[str]) -> str | None:
    if value is None:
        return None
    if len(value) <= limit:
        return value
    omitted.append(label)
    return value[:limit].rstrip() + "…"


def _packet_size(packet: ContextPacket) -> int:
    return len(packet.model_dump_json())


def retrieve_context(db: Session, user_id: UUID, request: ContextRetrieveRequest) -> ContextPacket:
    sections = set(request.sections)
    omitted: list[str] = []
    profile_data: ProfileContext | None = None
    goals: list[GoalContext] = []
    recent: list[LearningContext] = []
    sources: list[ContextSource] = []

    profile: LearnerProfile | None = None
    if "profile" in sections:
        profile = learner_profiles.get_profile(db, user_id)
        if profile is not None:
            profile_data = ProfileContext(
                background=_clip(profile.background, MAX_PROFILE_BACKGROUND, "profile.background", omitted),
                experience_level=profile.experience_level,
                preferences=profile.preferences,
            )
            sources.append(ContextSource(source_type="profile", source_id=user_id, observed_at=profile.updated_at))

    if "active_goals" in sections:
        all_goals = learning_goals.list_goals(db, user_id)
        active_goals = [goal for goal in all_goals if goal.status == "active"][:MAX_GOALS]
        if len(all_goals) > len(active_goals):
            omitted.append("active_goals.limit")
        for goal in active_goals:
            goals.append(GoalContext(
                id=goal.id,
                title=goal.title,
                description=_clip(goal.description, MAX_GOAL_DESCRIPTION, f"goal.{goal.id}.description", omitted),
                target_date=goal.target_date.isoformat() if goal.target_date else None,
                created_at=goal.created_at,
                updated_at=goal.updated_at,
            ))
            sources.append(ContextSource(
                source_type="learning_goal", source_id=goal.id, observed_at=goal.updated_at
            ))

    if "recent_learning" in sections and request.max_recent_sessions:
        sessions, has_more = learning_history.list_sessions(
            db, user_id, limit=request.max_recent_sessions, offset=0
        )
        for item in sessions:
            recent.append(LearningContext(
                id=item.id,
                title=item.title,
                started_at=item.started_at,
                summary=_clip(item.summary, MAX_SESSION_SUMMARY, f"session.{item.id}.summary", omitted),
                notes=_clip(item.notes, MAX_SESSION_NOTES, f"session.{item.id}.notes", omitted),
                source=item.source,
            ))
            sources.append(ContextSource(
                source_type="learning_session", source_id=item.id, observed_at=item.started_at
            ))
        if has_more:
            omitted.append("recent_learning.limit")

    packet = ContextPacket(
        generated_at=datetime.now(timezone.utc),
        purpose=request.purpose.strip() if request.purpose and request.purpose.strip() else None,
        profile=profile_data,
        active_goals=goals,
        recent_learning=recent,
        sources=sources,
        metadata=ContextMetadata(session_count=len(recent), goal_count=len(goals), character_count=0, omitted=omitted),
    )

    # Keep a hard serialized-size ceiling. Drop oldest low-priority records first,
    # then profile prose if the caller has unusually large structured content.
    while _packet_size(packet) > MAX_PACKET_CHARACTERS and packet.recent_learning:
        removed = packet.recent_learning.pop()
        packet.sources = [s for s in packet.sources if s.source_id != removed.id]
        packet.metadata.omitted.append("recent_learning.size_limit")
        packet.metadata.session_count -= 1
    while _packet_size(packet) > MAX_PACKET_CHARACTERS and packet.active_goals:
        removed = packet.active_goals.pop()
        packet.sources = [s for s in packet.sources if s.source_id != removed.id]
        packet.metadata.omitted.append("active_goals.size_limit")
        packet.metadata.goal_count -= 1
    if _packet_size(packet) > MAX_PACKET_CHARACTERS and packet.profile is not None:
        packet.profile.background = _clip(packet.profile.background, 300, "profile.background.size_limit", packet.metadata.omitted)
    packet.metadata.character_count = _packet_size(packet)
    return packet
