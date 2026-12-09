"""Provider-neutral chat completion types and interface."""

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class GenerationConfig:
    model: str
    temperature: float
    max_tokens: int
    timeout_seconds: float


@dataclass(frozen=True)
class LLMCompletion:
    text: str
    model: str


class LLMProvider(Protocol):
    """Interface implemented by each server-side language model provider."""

    provider_name: str

    def complete(
        self, messages: Sequence[ChatMessage], config: GenerationConfig
    ) -> LLMCompletion:
        """Generate one bounded completion from structured role messages."""
