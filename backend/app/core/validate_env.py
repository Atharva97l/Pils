"""Report environment consistency without printing secrets or connection URLs."""

from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

from app.core.config import BACKEND_DIR, settings

ROOT_DIR = BACKEND_DIR.parent
FRONTEND_ENV = ROOT_DIR / "frontend" / ".env.local"


def main() -> int:
    checks: list[tuple[str, bool, str]] = []
    backend_env = dotenv_values(BACKEND_DIR / ".env")
    frontend_env = dotenv_values(FRONTEND_ENV) if FRONTEND_ENV.is_file() else {}

    checks.append(("backend env file", (BACKEND_DIR / ".env").is_file(), "backend/.env"))
    checks.append(("DATABASE_URL loaded", bool(settings.database_url), "present" if settings.database_url else "missing"))

    parsed_url = None
    try:
        parsed_url = make_url(settings.database_url or "")
        checks.append(("SQLAlchemy URL parse", True, "valid"))
    except Exception:
        checks.append(("SQLAlchemy URL parse", False, "invalid"))

    if parsed_url is not None:
        checks.append(("Psycopg 3 driver", parsed_url.drivername == "postgresql+psycopg", parsed_url.drivername))
        checks.append(("Supabase Session Pooler", parsed_url.host.endswith(".pooler.supabase.com") and parsed_url.port == 5432, "port/host shape"))
        checks.append(("database password present", bool(parsed_url.password), "present" if parsed_url.password else "missing"))
        checks.append(("duplicate DATABASE_URL assignment", not settings.database_url.strip().lower().startswith("database_url="), "none" if not settings.database_url.strip().lower().startswith("database_url=") else "found"))

    backend_port = urlsplit(settings.backend_url).port
    mcp_port = urlsplit(settings.mcp_public_url or "").port
    checks.append(("BACKEND_URL port", backend_port == 8001, str(backend_port)))
    checks.append(("MCP_PUBLIC_URL port", mcp_port == 8001, str(mcp_port) if mcp_port else "missing"))

    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_TEST_CHAT_ID", "TELEGRAM_MODE"):
        count = Counter(
            line.split("=", 1)[0].strip()
            for line in (BACKEND_DIR / ".env").read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.lstrip().startswith("#")
        )[key]
        checks.append((f"{key} declaration count", count == 1, str(count)))

    checks.append(("GOOGLE_API_KEY name", "GOOGLE_API_KEY" in backend_env and "Google_api_key" not in backend_env, "standardized"))
    # Legacy variables may remain in a user's private env file. Validate the
    # active application settings rather than requiring credential-file edits.
    qdrant_active = hasattr(settings, "qdrant_url") or hasattr(settings, "qdrant_api_key")
    checks.append(("Qdrant inactive in backend settings", not qdrant_active and settings.vector_store_provider == "pgvector", "inactive"))
    checks.append(("LLM provider", settings.default_llm_provider.strip().lower() == "groq", "groq"))
    checks.append(("GROQ_API_KEY", bool(settings.groq_api_key and settings.groq_api_key.get_secret_value()), "configured" if settings.groq_api_key else "missing"))
    checks.append(("DEFAULT_LLM_MODEL", bool(settings.default_llm_model and settings.default_llm_model.strip()), "configured" if settings.default_llm_model else "missing"))
    checks.append(("LLM_REQUEST_TIMEOUT", settings.llm_request_timeout > 0, "configured"))
    checks.append(("pgvector V0.1", settings.vector_store_provider == "pgvector", settings.vector_store_provider))

    expected_dimensions = {"sentence-transformers/all-MiniLM-L6-v2": 384}
    expected = expected_dimensions.get(settings.embedding_model)
    dimensions_match = expected is not None and settings.embedding_dimensions == expected
    detail = f"configured={settings.embedding_dimensions}; model={expected if expected is not None else 'unknown'}"
    checks.append(("embedding dimension", dimensions_match, detail))

    frontend_url = frontend_env.get("VITE_SUPABASE_URL")
    backend_url = settings.supabase_url
    checks.append(("frontend env file", FRONTEND_ENV.is_file(), "frontend/.env.local" if FRONTEND_ENV.is_file() else "missing"))
    checks.append(("frontend Supabase URL", bool(frontend_url), "configured" if frontend_url else "missing"))
    checks.append(("Supabase URL parity", bool(frontend_url) and frontend_url == backend_url, "matches" if frontend_url == backend_url else "mismatch"))
    publishable_key = frontend_env.get("VITE_SUPABASE_PUBLISHABLE_KEY")
    checks.append(("frontend publishable key", bool(publishable_key), "configured" if publishable_key else "missing"))
    checks.append(("frontend API proxy", "/api" == (frontend_env.get("VITE_API_BASE_URL") or "/api"), "Vite /api proxy"))

    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}")
    return 0 if all(passed for _, passed, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
