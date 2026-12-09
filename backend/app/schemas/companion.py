"""Validated PILS Companion MCP inputs and integration status."""

from datetime import date
import json
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.context import ContextSection


class CompanionContextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: str = Field(min_length=1, max_length=300)
    context_sections: list[ContextSection] | None = Field(default=None, max_length=4)
    max_recent_sessions: int = Field(default=5, ge=0, le=10)

    @field_validator("purpose")
    @classmethod
    def purpose_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("purpose cannot be blank")
        return value

    @model_validator(mode="after")
    def sections_not_duplicated(self) -> "CompanionContextInput":
        if self.context_sections and len(set(self.context_sections)) != len(self.context_sections):
            raise ValueError("context_sections cannot contain duplicates")
        return self


ProficiencyLevel = Literal["not_assessed", "exposure", "beginner", "developing", "proficient", "advanced"]
EvidenceType = Literal[
    "introduced_by_assistant",
    "discussed_by_learner",
    "learner_explained_independently",
    "learner_solved_independently",
]


class ProficiencyEstimate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=1, max_length=200)
    estimated_level: ProficiencyLevel
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(min_length=1, max_length=1000)
    evidence_type: EvidenceType

    @field_validator("topic", "evidence")
    @classmethod
    def required_text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value

    @model_validator(mode="after")
    def evidence_limits_assessment(self) -> "ProficiencyEstimate":
        # Exposure through an assistant explanation or learner discussion is not
        # evidence of independent understanding.
        if self.evidence_type in {"introduced_by_assistant", "discussed_by_learner"} and self.estimated_level not in {
            "not_assessed", "exposure"
        }:
            raise ValueError("Introduced or discussed concepts cannot be recorded above exposure without independent evidence")
        if self.evidence_type in {"introduced_by_assistant", "discussed_by_learner"} and self.confidence > 0.5:
            raise ValueError("Confidence must be at most 0.5 without independent learner evidence")
        return self


class SaveLearningSummaryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    session_date: date
    summary: str = Field(min_length=1, max_length=4000)
    topics_studied: list[str] = Field(default_factory=list, max_length=30)
    concepts_introduced: list[str] = Field(default_factory=list, max_length=30)
    concepts_demonstrated: list[str] = Field(default_factory=list, max_length=30)
    problems_attempted: list[str] = Field(default_factory=list, max_length=30)
    problems_solved: list[str] = Field(default_factory=list, max_length=30)
    difficulty_areas: list[str] = Field(default_factory=list, max_length=30)
    misconceptions: list[str] = Field(default_factory=list, max_length=30)
    open_questions: list[str] = Field(default_factory=list, max_length=30)
    recommended_next_steps: list[str] = Field(default_factory=list, max_length=30)
    proficiency_estimates: list[ProficiencyEstimate] = Field(default_factory=list, max_length=30)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("title", "summary")
    @classmethod
    def required_text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value

    @field_validator(
        "topics_studied", "concepts_introduced", "concepts_demonstrated", "problems_attempted",
        "problems_solved", "difficulty_areas", "misconceptions", "open_questions", "recommended_next_steps",
    )
    @classmethod
    def bounded_nonblank_items(cls, values: list[str]) -> list[str]:
        cleaned = [item.strip() for item in values]
        if any(not item for item in cleaned):
            raise ValueError("List items cannot be blank")
        if any(len(item) > 300 for item in cleaned):
            raise ValueError("List items must be at most 300 characters")
        return cleaned

    @field_validator("idempotency_key")
    @classmethod
    def key_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("idempotency_key cannot be blank")
        return value.strip() if value else None

    @model_validator(mode="after")
    def structured_capture_is_bounded(self) -> "SaveLearningSummaryInput":
        capture = self.model_dump(mode="json", exclude={"summary", "idempotency_key"})
        if len(json.dumps(capture, separators=(",", ":"))) > 16_000:
            raise ValueError("Structured learning details must fit within 16,000 characters")
        return self


class SaveLearningSummaryResult(BaseModel):
    session_id: UUID
    title: str
    topics: list[str]
    observations_saved: int
    duplicate: bool
    source: Literal["chatgpt"] = "chatgpt"


class CompanionStatus(BaseModel):
    server_status: Literal["available"]
    mcp_endpoint: str
    transport: Literal["streamable-http"]
    authentication: Literal["oauth-2.1"]
    authentication_status: Literal["connected", "not_connected"]
    last_successful_tool_request: str | None
    learning_summaries_saved: int
    revocable: bool = True
