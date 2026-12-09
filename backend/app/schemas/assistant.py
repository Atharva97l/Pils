"""Request and response schemas for the PILS study assistant."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.context import ContextMetadata, ContextSection


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
    purpose: str | None = Field(default=None, max_length=300)
    context_sections: list[ContextSection] | None = Field(default=None, max_length=3)
    max_recent_sessions: int = Field(default=5, ge=0, le=10)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question cannot be blank")
        return value

    @field_validator("context_sections")
    @classmethod
    def sections_must_be_unique(cls, value: list[ContextSection] | None) -> list[ContextSection] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("Context sections must not contain duplicates")
        return value


class AssistantContextSource(BaseModel):
    source_type: str
    source_id: str
    observed_at: datetime
    label: str


class AssistantResponse(BaseModel):
    answer: str = Field(min_length=1, max_length=12000)
    generated_at: datetime
    provider: str
    model: str
    context_sources: list[AssistantContextSource]
    context_metadata: ContextMetadata
