"""Small registry for the configured LLM provider."""

from app.core.config import settings
from app.llm.errors import LLMConfigurationError
from app.llm.groq_provider import GroqProvider
from app.llm.protocol import LLMProvider


def get_llm_provider() -> LLMProvider:
    provider_name = settings.default_llm_provider.strip().lower()
    if provider_name != "groq":
        raise LLMConfigurationError("The configured LLM provider is not available")
    if settings.groq_api_key is None or not settings.groq_api_key.get_secret_value():
        raise LLMConfigurationError("GROQ_API_KEY is not configured in backend settings")
    if settings.default_llm_model is None or not settings.default_llm_model.strip():
        raise LLMConfigurationError("DEFAULT_LLM_MODEL is not configured in backend settings")
    return GroqProvider(
        api_key=settings.groq_api_key.get_secret_value(),
        timeout_seconds=settings.llm_request_timeout,
    )
