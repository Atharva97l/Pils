"""Validated learning session request and response models."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LearningSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    started_at: datetime
    ended_at: datetime | None = None
    summary: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=20000)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value

    @field_validator("started_at", "ended_at")
    @classmethod
    def timestamps_must_include_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Timestamps must include a timezone")
        return value

    @model_validator(mode="after")
    def end_after_start(self) -> "LearningSessionCreate":
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at must be at or after started_at")
        return self


class LearningSessionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    summary: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=20000)

    @field_validator("started_at")
    @classmethod
    def started_at_cannot_be_null(cls, value: datetime | None) -> datetime:
        if value is None:
            raise ValueError("started_at cannot be null")
        return value

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("Title cannot be null")
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value

    @field_validator("started_at", "ended_at")
    @classmethod
    def timestamps_must_include_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Timestamps must include a timezone")
        return value

    @model_validator(mode="after")
    def require_valid_update(self) -> "LearningSessionPatch":
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        return self


class LearningSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    started_at: datetime
    ended_at: datetime | None
    summary: str | None
    notes: str | None
    source: Literal["manual", "PILS", "chatgpt"]
    created_at: datetime
    updated_at: datetime


class LearningSessionPage(BaseModel):
    items: list[LearningSessionRead]
    limit: int
    offset: int
    has_more: bool
