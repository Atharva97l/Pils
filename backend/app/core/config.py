"""Settings loaded from the existing backend environment file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "PILS"
    app_env: str = "development"
    debug: bool = False
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8001"
    mcp_public_url: str | None = None
    mcp_path: str = "/mcp"
    mcp_server_name: str = "PILS Companion"
    cors_origins: str = "http://localhost:5173"
    supabase_url: str | None = None
    supabase_secret_key: str | None = None
    database_url: str | None = None
    google_api_key: str | None = None
    groq_api_key: SecretStr | None = None
    default_llm_provider: str = "groq"
    default_llm_model: str | None = None
    llm_request_timeout: float = Field(default=45.0, gt=0, le=180)
    embedding_provider: str = "sentence-transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimensions: int = 384
    vector_store_provider: Literal["pgvector"] = "pgvector"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
