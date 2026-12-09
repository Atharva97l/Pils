"""Validated learner profile request and response schemas."""

from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ExperienceLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class ExplanationDepth(StrEnum):
    BRIEF = "brief"
    BALANCED = "balanced"
    DETAILED = "detailed"


class LearningPace(StrEnum):
    RELAXED = "relaxed"
    STEADY = "steady"
    INTENSIVE = "intensive"


class ContentFormat(StrEnum):
    TEXT = "text"
    VIDEO = "video"
    AUDIO = "audio"
    INTERACTIVE = "interactive"
    EXAMPLES = "examples"


class LearnerPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation_depth: ExplanationDepth | None = None
    learning_pace: LearningPace | None = None
    content_formats: list[ContentFormat] = Field(default_factory=list, max_length=5)

    @field_validator("content_formats")
    @classmethod
    def content_formats_must_be_unique(cls, values: list[ContentFormat]) -> list[ContentFormat]:
        if len(values) != len(set(values)):
            raise ValueError("Content formats must not contain duplicates")
        return values


class LearnerPreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation_depth: ExplanationDepth | None = None
    learning_pace: LearningPace | None = None
    content_formats: list[ContentFormat] = Field(default_factory=list, max_length=5)

    @field_validator("content_formats")
    @classmethod
    def content_formats_must_be_unique(cls, values: list[ContentFormat]) -> list[ContentFormat]:
        if len(values) != len(set(values)):
            raise ValueError("Content formats must not contain duplicates")
        return values

    @model_validator(mode="after")
    def require_preference_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one preference to update")
        return self


class LearnerProfilePut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    background: str | None = Field(default=None, max_length=2000)
    experience_level: ExperienceLevel | None = None
    preferences: LearnerPreferences = Field(default_factory=LearnerPreferences)

    @field_validator("background")
    @classmethod
    def normalize_background(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LearnerProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    background: str | None = Field(default=None, max_length=2000)
    experience_level: ExperienceLevel | None = None
    preferences: LearnerPreferencesPatch = Field(default_factory=LearnerPreferencesPatch)

    @field_validator("background")
    @classmethod
    def normalize_background(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def require_profile_change(self) -> Self:
        changed = self.model_fields_set - {"preferences"}
        preferences_changed = (
            "preferences" in self.model_fields_set
            and bool(self.preferences.model_fields_set)
        )
        if not changed and not preferences_changed:
            raise ValueError("Provide at least one profile field to update")
        return self


class LearnerProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    background: str | None
    experience_level: ExperienceLevel | None
    preferences: LearnerPreferences
    created_at: datetime | None
    updated_at: datetime | None
