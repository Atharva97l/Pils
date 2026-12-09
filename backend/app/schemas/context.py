"""Provider-neutral bounded learner context packet."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ContextSection = Literal["profile", "active_goals", "recent_learning", "knowledge_observations"]


class ContextRetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: str | None = Field(default=None, max_length=300)
    sections: list[ContextSection] = Field(
        default_factory=lambda: ["profile", "active_goals", "recent_learning", "knowledge_observations"], max_length=4
    )
    max_recent_sessions: int = Field(default=5, ge=0, le=10)


class ProfileContext(BaseModel):
    background: str | None
    experience_level: str | None
    preferences: dict[str, object]


class GoalContext(BaseModel):
    id: UUID
    title: str
    description: str | None
    target_date: str | None
    created_at: datetime
    updated_at: datetime


class LearningContext(BaseModel):
    id: UUID
    title: str
    started_at: datetime
    summary: str | None
    notes: str | None
    source: Literal["manual", "PILS", "chatgpt"]
    recommended_next_steps: list[str] = Field(default_factory=list, max_length=10)


class KnowledgeObservationContext(BaseModel):
    id: UUID
    topic: str
    proficiency_level: str
    confidence: float
    evidence: str
    evidence_type: str
    source: str
    source_session_id: UUID | None
    observed_at: datetime
    created_at: datetime


class ContextSource(BaseModel):
    source_type: Literal["profile", "learning_goal", "learning_session", "knowledge_observation"]
    source_id: UUID
    observed_at: datetime


class ContextMetadata(BaseModel):
    session_count: int
    goal_count: int
    character_count: int
    omitted: list[str] = Field(default_factory=list)


class ContextPacket(BaseModel):
    generated_at: datetime
    purpose: str | None
    profile: ProfileContext | None
    active_goals: list[GoalContext]
    recent_learning: list[LearningContext]
    knowledge_observations: list[KnowledgeObservationContext] = Field(default_factory=list)
    sources: list[ContextSource]
    metadata: ContextMetadata
