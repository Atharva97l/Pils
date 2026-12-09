"""Sanitized LLM errors surfaced by provider adapters and API routes."""


class LLMConfigurationError(Exception):
    """The selected provider cannot be configured from server settings."""


class LLMProviderError(Exception):
    """The provider rejected or failed a generation request."""


class LLMTimeoutError(LLMProviderError):
    """The provider did not respond within the configured timeout."""


class LLMResponseError(LLMProviderError):
    """The provider returned a response that cannot be used."""
