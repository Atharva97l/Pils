"""MCP tools that delegate to PILS services and OAuth identity."""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app.core.config import settings
from app.database.connection import SessionLocal
from app.schemas.companion import CompanionContextInput, SaveLearningSummaryInput
from app.schemas.context import ContextRetrieveRequest
from app.services.companion_oauth import (
    OAUTH_SCOPES,
    DatabaseOAuthProvider,
    mark_token_used,
    mcp_endpoint,
    oauth_issuer,
)
from app.services.context import retrieve_context
from app.services.learning_history import save_companion_summary

READ_DESCRIPTION = (
    "Retrieve the authenticated learner's current PILS context before providing personalized educational "
    "explanations, study plans, revision recommendations or learning guidance. Use this tool when the learner "
    "is asking for personalized educational assistance."
)
WRITE_DESCRIPTION = (
    "Save a concise structured summary of the current learning conversation to PILS. Use this when the learner "
    "explicitly asks to save, remember, record or update what they learned. Extract concepts introduced, concepts "
    "the learner demonstrated understanding of, difficulties, misconceptions, unresolved questions and next steps. "
    "Do not save unrelated conversations. Never infer mastery from an assistant explanation alone."
)

oauth_provider = DatabaseOAuthProvider()
auth_settings = AuthSettings(
    issuer_url=oauth_issuer(),
    resource_server_url=mcp_endpoint(),
    client_registration_options=ClientRegistrationOptions(
        enabled=True,
        valid_scopes=OAUTH_SCOPES,
        default_scopes=OAUTH_SCOPES,
    ),
    revocation_options={"enabled": True},
    validate_token_resource=True,
)

server = MCPServer(
    name=settings.mcp_server_name,
    version="0.1.0",
    instructions=(
        "Use get_learner_context for personalized learning only when relevant. Call save_learning_summary only "
        "after the learner explicitly asks PILS to save or update learning information. Summarize the current "
        "learning conversation; do not save unrelated content, change profile or goals, or infer mastery from "
        "assistant teaching. Preserve uncertainty and cite concrete evidence."
    ),
    auth_server_provider=oauth_provider,
    auth=auth_settings,
)


def _authenticated_user(required_scope: str):
    token = get_access_token()
    if token is None or token.subject is None:
        raise RuntimeError("PILS Companion authorization is required")
    if required_scope not in token.scopes:
        raise RuntimeError(f"PILS Companion authorization is missing required scope: {required_scope}")
    try:
        user_id = UUID(token.subject)
    except ValueError as exc:
        raise RuntimeError("PILS Companion token has an invalid user identity") from exc
    return user_id


def _reject_unlisted_arguments(context: Context, allowed: set[str]) -> None:
    """Reject extra wire arguments, including attempted ownership overrides."""
    params = context.request_context.params or {}
    raw_arguments = params.get("arguments") if isinstance(params, dict) else None
    if isinstance(raw_arguments, dict):
        unexpected = set(raw_arguments) - allowed
        if unexpected:
            raise ToolError("Unsupported tool argument(s): " + ", ".join(sorted(unexpected)))


@server.tool(
    description=READ_DESCRIPTION,
    meta={"securitySchemes": [{"type": "oauth2", "scopes": ["pils:context:read"]}]},
)
def get_learner_context(
    context: Context,
    purpose: Annotated[str, Field(min_length=1, max_length=300)],
    context_sections: list[str] | None = None,
    max_recent_sessions: Annotated[int, Field(ge=0, le=10)] = 5,
) -> dict[str, Any]:
    """Return the current authenticated learner context with provenance."""
    _reject_unlisted_arguments(context, {"purpose", "context_sections", "max_recent_sessions"})
    raw = CompanionContextInput.model_validate({
        "purpose": purpose,
        "context_sections": context_sections,
        "max_recent_sessions": max_recent_sessions,
    })
    user_id = _authenticated_user("pils:context:read")
    request = ContextRetrieveRequest(
        purpose=raw.purpose,
        sections=raw.context_sections or ["profile", "active_goals", "recent_learning", "knowledge_observations"],
        max_recent_sessions=raw.max_recent_sessions,
    )
    with SessionLocal() as db:
        packet = retrieve_context(db, user_id, request)
        mark_token_used(get_access_token())
        return packet.model_dump(mode="json")


@server.tool(
    description=WRITE_DESCRIPTION,
    meta={"securitySchemes": [{"type": "oauth2", "scopes": ["pils:learning:write"]}]},
)
def save_learning_summary(
    context: Context,
    title: Annotated[str, Field(min_length=1, max_length=200)],
    session_date: date,
    summary: Annotated[str, Field(min_length=1, max_length=4000)],
    topics_studied: list[str] | None = None,
    concepts_introduced: list[str] | None = None,
    concepts_demonstrated: list[str] | None = None,
    problems_attempted: list[str] | None = None,
    problems_solved: list[str] | None = None,
    difficulty_areas: list[str] | None = None,
    misconceptions: list[str] | None = None,
    open_questions: list[str] | None = None,
    recommended_next_steps: list[str] | None = None,
    proficiency_estimates: list[dict[str, Any]] | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Persist the explicitly requested summary through Learning History service."""
    _reject_unlisted_arguments(context, {
        "title", "session_date", "summary", "topics_studied", "concepts_introduced",
        "concepts_demonstrated", "problems_attempted", "problems_solved", "difficulty_areas",
        "misconceptions", "open_questions", "recommended_next_steps", "proficiency_estimates",
        "idempotency_key",
    })
    raw = SaveLearningSummaryInput.model_validate({
        "title": title,
        "session_date": session_date,
        "summary": summary,
        "topics_studied": topics_studied or [],
        "concepts_introduced": concepts_introduced or [],
        "concepts_demonstrated": concepts_demonstrated or [],
        "problems_attempted": problems_attempted or [],
        "problems_solved": problems_solved or [],
        "difficulty_areas": difficulty_areas or [],
        "misconceptions": misconceptions or [],
        "open_questions": open_questions or [],
        "recommended_next_steps": recommended_next_steps or [],
        "proficiency_estimates": proficiency_estimates or [],
        "idempotency_key": idempotency_key,
    })
    user_id = _authenticated_user("pils:learning:write")
    with SessionLocal() as db:
        result = save_companion_summary(db, user_id, raw)
        mark_token_used(get_access_token())
        return result.model_dump(mode="json")


def build_mcp_asgi_app():
    """Create the SDK-managed Streamable HTTP application mounted at /mcp."""
    from urllib.parse import urlsplit

    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    allowed_hosts: set[str] = set()
    for raw_url in (settings.mcp_public_url, settings.backend_url):
        if raw_url:
            parsed = urlsplit(raw_url)
            if parsed.netloc:
                allowed_hosts.add(parsed.netloc)
    if not allowed_hosts:
        allowed_hosts.update({"localhost:8001", "127.0.0.1:8001"})
    application = server.streamable_http_app(
        streamable_http_path=settings.mcp_path if settings.mcp_path.startswith("/") else f"/{settings.mcp_path}",
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=sorted(allowed_hosts),
        ),
    )

    async def oauth_metadata(_request):
        issuer = oauth_issuer()
        return JSONResponse(
            {
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{issuer}/token",
                "registration_endpoint": f"{issuer}/register",
                "revocation_endpoint": f"{issuer}/revoke",
                # OpenAI-hosted OAuth clients validate RFC 9207 issuer
                # identification on every authorization redirect.
                "authorization_response_iss_parameter_supported": True,
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "token_endpoint_auth_methods_supported": ["none"],
                "code_challenge_methods_supported": ["S256"],
                "scopes_supported": OAUTH_SCOPES,
            },
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, OPTIONS",
                "Cache-Control": "public, max-age=300",
            },
        )

    # The SDK's metadata defaults advertise confidential client methods, while
    # this server deliberately accepts public clients only. Publish the exact
    # supported method so OAuth clients cannot select a mode the server rejects.
    application.routes.insert(0, Route(
        "/.well-known/oauth-authorization-server",
        oauth_metadata,
        methods=["GET", "OPTIONS"],
    ))
    return application
