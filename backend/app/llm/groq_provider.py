"""Groq chat-completions adapter for the installed Groq Python SDK."""

from collections.abc import Sequence

from groq import APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, Groq, RateLimitError

from app.llm.errors import LLMProviderError, LLMResponseError, LLMTimeoutError
from app.llm.protocol import ChatMessage, GenerationConfig, LLMCompletion


class GroqProvider:
    provider_name = "groq"

    def __init__(self, *, api_key: str, timeout_seconds: float) -> None:
        self._client = Groq(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        self._timeout_seconds = timeout_seconds

    def complete(self, messages: Sequence[ChatMessage], config: GenerationConfig) -> LLMCompletion:
        try:
            response = self._client.chat.completions.create(
                model=config.model,
                messages=[{"role": message.role, "content": message.content} for message in messages],
                temperature=config.temperature,
                max_tokens=config.max_tokens,
                timeout=min(config.timeout_seconds, self._timeout_seconds),
            )
        except APITimeoutError as exc:
            raise LLMTimeoutError("Groq request timed out") from exc
        except AuthenticationError as exc:
            raise LLMProviderError("Groq authentication failed; check server configuration") from exc
        except RateLimitError as exc:
            raise LLMProviderError("Groq rate limit reached; try again shortly") from exc
        except APIConnectionError as exc:
            raise LLMProviderError("Could not connect to the Groq service") from exc
        except APIStatusError as exc:
            raise LLMProviderError("Groq could not complete the request") from exc
        except Exception as exc:
            # Keep SDK internals, request payloads, and credentials out of API errors/logs.
            raise LLMProviderError("Groq returned an unexpected provider error") from exc

        try:
            choice = response.choices[0]
            content = choice.message.content
            model = response.model
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMResponseError("Groq returned an invalid response") from exc
        if not isinstance(content, str) or not content.strip() or not isinstance(model, str) or not model:
            raise LLMResponseError("Groq returned an empty or invalid response")
        return LLMCompletion(text=content.strip(), model=model)
