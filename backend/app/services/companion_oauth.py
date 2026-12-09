"""Per-user OAuth 2.1 authorization-code and token storage for MCP clients."""

from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import secrets
from urllib.parse import urlencode, urlsplit, urlunsplit
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    OAuthClientInformationFull,
    OAuthToken,
    RegistrationError,
    RefreshToken,
    TokenError,
)

from app.core.config import settings
from app.database.connection import SessionLocal
from app.models.companion_oauth import (
    CompanionAuthorizationCode,
    CompanionAuthorizationRequest,
    CompanionOAuthClient,
    CompanionOAuthToken,
)

ACCESS_TOKEN_SECONDS = 3600
REFRESH_TOKEN_SECONDS = 60 * 60 * 24 * 30
AUTH_CODE_SECONDS = 300
OAUTH_SCOPES = ["pils:context:read", "pils:learning:write", "offline_access"]


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def mcp_endpoint() -> str:
    base = (settings.mcp_public_url or settings.backend_url).rstrip("/")
    path = settings.mcp_path if settings.mcp_path.startswith("/") else f"/{settings.mcp_path}"
    return base if base.endswith(path) else f"{base}{path}"


def oauth_issuer() -> str:
    parsed = urlsplit((settings.mcp_public_url or settings.backend_url).rstrip("/"))
    return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _client_model(row: CompanionOAuthClient) -> OAuthClientInformationFull:
    return OAuthClientInformationFull.model_validate(row.client_metadata)


class DatabaseOAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    """MCP SDK OAuth provider storing only hashes of issued codes and tokens."""

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        with SessionLocal() as db:
            row = db.get(CompanionOAuthClient, client_id)
            return _client_model(row) if row else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if client_info.token_endpoint_auth_method != "none":
            # ChatGPT's custom MCP client uses public OAuth clients and PKCE.
            raise RegistrationError(
                error="invalid_client_metadata",
                error_description="PILS Companion requires public OAuth clients using PKCE (token_endpoint_auth_method=none)",
            )
        for redirect in client_info.redirect_uris or []:
            parsed = urlsplit(str(redirect))
            hostname = (parsed.hostname or "").lower()
            loopback = hostname == "localhost"
            try:
                loopback = loopback or ipaddress.ip_address(hostname).is_loopback
            except ValueError:
                pass
            if parsed.scheme != "https" and not (loopback and parsed.scheme == "http"):
                raise RegistrationError(
                    error="invalid_redirect_uri",
                    error_description="OAuth redirects must use HTTPS, except for local loopback clients",
                )
            if not loopback and hostname != "chatgpt.com":
                raise RegistrationError(
                    error="invalid_redirect_uri",
                    error_description="PILS Companion currently allows ChatGPT and local MCP test client redirects",
                )
        metadata = client_info.model_dump(mode="json", exclude_none=True)
        with SessionLocal() as db:
            db.merge(CompanionOAuthClient(client_id=client_info.client_id, client_metadata=metadata))
            db.commit()

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        expected_resource = mcp_endpoint()
        if params.resource and params.resource.rstrip("/") != expected_resource.rstrip("/"):
            raise AuthorizeError(error="invalid_target", error_description="OAuth resource does not match this PILS MCP server")
        client_scopes = set((client.scope or "").split()) or set(OAUTH_SCOPES)
        requested_scopes = set(params.scopes or client_scopes)
        if not requested_scopes.issubset(client_scopes) or not requested_scopes.issubset(OAUTH_SCOPES):
            raise AuthorizeError(error="invalid_scope", error_description="The client requested unsupported PILS permissions")
        req_id = uuid4()
        with SessionLocal() as db:
            db.add(CompanionAuthorizationRequest(
                id=req_id,
                client_id=client.client_id,
                redirect_uri=str(params.redirect_uri),
                redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
                state=params.state,
                code_challenge=params.code_challenge,
                scopes=sorted(requested_scopes),
                resource=params.resource or expected_resource,
                expires_at=_now() + timedelta(seconds=AUTH_CODE_SECONDS),
            ))
            db.commit()
        return f"{settings.frontend_url.rstrip('/')}/companion/authorize?request_id={req_id}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        with SessionLocal() as db:
            row = db.get(CompanionAuthorizationCode, _hash(authorization_code))
            if row is None or row.client_id != client.client_id or row.consumed_at is not None or row.expires_at <= _now():
                return None
            return AuthorizationCode(
                code=authorization_code,
                scopes=row.scopes,
                expires_at=row.expires_at.timestamp(),
                client_id=row.client_id,
                code_challenge=row.code_challenge,
                redirect_uri=row.redirect_uri,
                redirect_uri_provided_explicitly=row.redirect_uri_provided_explicitly,
                resource=row.resource,
                subject=str(row.user_id),
            )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        with SessionLocal() as db:
            now = _now()
            row = db.execute(update(CompanionAuthorizationCode).where(
                CompanionAuthorizationCode.code_hash == _hash(authorization_code.code),
                CompanionAuthorizationCode.client_id == client.client_id,
                CompanionAuthorizationCode.redirect_uri == str(authorization_code.redirect_uri),
                CompanionAuthorizationCode.code_challenge == authorization_code.code_challenge,
                CompanionAuthorizationCode.consumed_at.is_(None),
                CompanionAuthorizationCode.expires_at > now,
            ).values(consumed_at=now).returning(
                CompanionAuthorizationCode.user_id,
                CompanionAuthorizationCode.client_id,
                CompanionAuthorizationCode.scopes,
                CompanionAuthorizationCode.resource,
            )).one_or_none()
            if row is None:
                raise TokenError(error="invalid_grant", error_description="Authorization code is expired or already used")
            token = self._issue_pair(
                db, user_id=row.user_id, client_id=row.client_id, scopes=row.scopes, resource=row.resource
            )
            db.commit()
            return token

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        with SessionLocal() as db:
            row = db.get(CompanionOAuthToken, _hash(refresh_token))
            if row is None or row.token_type != "refresh" or row.client_id != client.client_id:
                return None
            if row.revoked_at is not None or row.expires_at <= _now():
                return None
            return RefreshToken(
                token=refresh_token, client_id=row.client_id, scopes=row.scopes,
                expires_at=int(row.expires_at.timestamp()), resource=row.resource, subject=str(row.user_id),
            )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        with SessionLocal() as db:
            now = _now()
            row = db.execute(update(CompanionOAuthToken).where(
                CompanionOAuthToken.token_hash == _hash(refresh_token.token),
                CompanionOAuthToken.token_type == "refresh",
                CompanionOAuthToken.client_id == client.client_id,
                CompanionOAuthToken.revoked_at.is_(None),
                CompanionOAuthToken.expires_at > now,
            ).values(revoked_at=now).returning(
                CompanionOAuthToken.session_id,
                CompanionOAuthToken.user_id,
                CompanionOAuthToken.client_id,
                CompanionOAuthToken.scopes,
                CompanionOAuthToken.resource,
            )).one_or_none()
            if row is None:
                raise TokenError(error="invalid_grant", error_description="Refresh token is expired or revoked")
            granted_scopes = scopes or row.scopes
            if not set(granted_scopes).issubset(row.scopes):
                raise TokenError(error="invalid_grant", error_description="Refresh token client or scopes do not match")
            db.execute(update(CompanionOAuthToken).where(
                CompanionOAuthToken.session_id == row.session_id,
                CompanionOAuthToken.revoked_at.is_(None),
            ).values(revoked_at=now))
            token = self._issue_pair(db, user_id=row.user_id, client_id=row.client_id, scopes=granted_scopes, resource=row.resource)
            db.commit()
            return token

    async def load_access_token(self, token: str) -> AccessToken | None:
        with SessionLocal() as db:
            row = db.get(CompanionOAuthToken, _hash(token))
            if row is None or row.token_type != "access" or row.revoked_at is not None or row.expires_at <= _now():
                return None
            return AccessToken(
                token=token, client_id=row.client_id, scopes=row.scopes,
                expires_at=int(row.expires_at.timestamp()), resource=row.resource, subject=str(row.user_id),
                claims={"token_hash": row.token_hash, "session_id": str(row.session_id)},
            )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        with SessionLocal() as db:
            row = db.get(CompanionOAuthToken, _hash(token.token))
            if row is not None:
                db.execute(update(CompanionOAuthToken).where(
                    CompanionOAuthToken.session_id == row.session_id,
                    CompanionOAuthToken.revoked_at.is_(None),
                ).values(revoked_at=_now()))
                db.commit()

    def _issue_pair(
        self, db: Session, *, user_id: UUID, client_id: str, scopes: list[str], resource: str | None
    ) -> OAuthToken:
        access = secrets.token_urlsafe(36)
        refresh = secrets.token_urlsafe(48)
        now = _now()
        session_id = uuid4()
        db.add_all([
            CompanionOAuthToken(
                token_hash=_hash(access), token_type="access", session_id=session_id,
                client_id=client_id, user_id=user_id, scopes=scopes, resource=resource,
                expires_at=now + timedelta(seconds=ACCESS_TOKEN_SECONDS),
            ),
            CompanionOAuthToken(
                token_hash=_hash(refresh), token_type="refresh", session_id=session_id,
                client_id=client_id, user_id=user_id, scopes=scopes, resource=resource,
                expires_at=now + timedelta(seconds=REFRESH_TOKEN_SECONDS),
            ),
        ])
        return OAuthToken(
            access_token=access,
            refresh_token=refresh,
            expires_in=ACCESS_TOKEN_SECONDS,
            scope=" ".join(scopes),
        )


oauth_provider = DatabaseOAuthProvider()


def authorization_request_info(db: Session, request_id: UUID) -> dict[str, object]:
    row = db.get(CompanionAuthorizationRequest, request_id)
    if row is None or row.consumed_at is not None or row.expires_at <= _now():
        raise HTTPException(status_code=404, detail="This authorization request has expired")
    client = db.get(CompanionOAuthClient, row.client_id)
    if client is None:
        raise HTTPException(status_code=400, detail="OAuth client is no longer registered")
    metadata = client.client_metadata
    return {
        "client_name": metadata.get("client_name") or "External AI client",
        "scopes": row.scopes,
        "permissions": [
            "Read your learner profile, active goals, recent learning sessions and saved knowledge observations"
            if "pils:context:read" in row.scopes else None,
            "Save a learning session and evidence-backed knowledge observations when you explicitly ask"
            if "pils:learning:write" in row.scopes else None,
        ],
    }


def approve_authorization(db: Session, request_id: UUID, user_id: UUID) -> str:
    row = db.get(CompanionAuthorizationRequest, request_id)
    if row is None or row.consumed_at is not None or row.expires_at <= _now():
        raise HTTPException(status_code=404, detail="This authorization request has expired")
    client = db.get(CompanionOAuthClient, row.client_id)
    if client is None:
        raise HTTPException(status_code=400, detail="OAuth client is no longer registered")
    client_info = _client_model(client)
    if row.redirect_uri not in {str(uri) for uri in (client_info.redirect_uris or [])}:
        raise HTTPException(status_code=400, detail="OAuth redirect URI is not registered for this client")
    # Atomically consume the consent request before issuing its one-use code.
    now = _now()
    consumed = db.execute(update(CompanionAuthorizationRequest).where(
        CompanionAuthorizationRequest.id == request_id,
        CompanionAuthorizationRequest.consumed_at.is_(None),
        CompanionAuthorizationRequest.expires_at > now,
    ).values(consumed_at=now).returning(
        CompanionAuthorizationRequest.client_id,
        CompanionAuthorizationRequest.redirect_uri,
        CompanionAuthorizationRequest.redirect_uri_provided_explicitly,
        CompanionAuthorizationRequest.code_challenge,
        CompanionAuthorizationRequest.scopes,
        CompanionAuthorizationRequest.resource,
    )).one_or_none()
    if consumed is None:
        raise HTTPException(status_code=404, detail="This authorization request has expired")
    code = secrets.token_urlsafe(32)
    db.add(CompanionAuthorizationCode(
        code_hash=_hash(code),
        client_id=consumed.client_id,
        user_id=user_id,
        redirect_uri=consumed.redirect_uri,
        redirect_uri_provided_explicitly=consumed.redirect_uri_provided_explicitly,
        code_challenge=consumed.code_challenge,
        scopes=consumed.scopes,
        resource=consumed.resource,
        expires_at=_now() + timedelta(seconds=AUTH_CODE_SECONDS),
    ))
    db.commit()
    parsed = urlsplit(consumed.redirect_uri)
    query = parsed.query
    additions = {"code": code, "iss": oauth_issuer()}
    if row.state is not None:
        additions["state"] = row.state
    encoded = urlencode(additions)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, f"{query}&{encoded}" if query else encoded, parsed.fragment))


def deny_authorization(db: Session, request_id: UUID) -> str:
    row = db.get(CompanionAuthorizationRequest, request_id)
    if row is None or row.consumed_at is not None or row.expires_at <= _now():
        raise HTTPException(status_code=404, detail="This authorization request has expired")
    now = _now()
    consumed = db.execute(update(CompanionAuthorizationRequest).where(
        CompanionAuthorizationRequest.id == request_id,
        CompanionAuthorizationRequest.consumed_at.is_(None),
        CompanionAuthorizationRequest.expires_at > now,
    ).values(consumed_at=now).returning(
        CompanionAuthorizationRequest.redirect_uri,
        CompanionAuthorizationRequest.state,
    )).one_or_none()
    if consumed is None:
        raise HTTPException(status_code=404, detail="This authorization request has expired")
    db.commit()
    parsed = urlsplit(consumed.redirect_uri)
    additions = {
        "error": "access_denied",
        "error_description": "The learner declined PILS Companion access",
        "iss": oauth_issuer(),
    }
    if consumed.state is not None:
        additions["state"] = consumed.state
    encoded = urlencode(additions)
    query = f"{parsed.query}&{encoded}" if parsed.query else encoded
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, parsed.fragment))


def revoke_user_tokens(db: Session, user_id: UUID) -> None:
    db.execute(update(CompanionOAuthToken).where(
        CompanionOAuthToken.user_id == user_id,
        CompanionOAuthToken.revoked_at.is_(None),
    ).values(revoked_at=_now()))
    db.commit()


def companion_status(db: Session, user_id: UUID) -> dict[str, object]:
    from app.models.learning_session import LearningSession
    now = _now()
    active = db.scalar(select(func.count()).select_from(CompanionOAuthToken).where(
        CompanionOAuthToken.user_id == user_id,
        CompanionOAuthToken.token_type == "refresh",
        CompanionOAuthToken.revoked_at.is_(None),
        CompanionOAuthToken.expires_at > now,
    )) or 0
    last_used = db.scalar(select(func.max(CompanionOAuthToken.last_used_at)).where(
        CompanionOAuthToken.user_id == user_id,
    ))
    summaries = db.scalar(select(func.count()).select_from(LearningSession).where(
        LearningSession.user_id == user_id,
        LearningSession.source == "chatgpt",
    )) or 0
    return {
        "server_status": "available",
        "mcp_endpoint": mcp_endpoint(),
        "transport": "streamable-http",
        "authentication": "oauth-2.1",
        "authentication_status": "connected" if active else "not_connected",
        "last_successful_tool_request": last_used.isoformat() if last_used else None,
        "learning_summaries_saved": summaries,
        "revocable": True,
    }


def mark_token_used(token: AccessToken) -> None:
    token_hash = (token.claims or {}).get("token_hash")
    if not isinstance(token_hash, str):
        return
    with SessionLocal() as db:
        row = db.get(CompanionOAuthToken, token_hash)
        if row and row.token_type == "access" and row.revoked_at is None and row.expires_at > _now():
            row.last_used_at = _now()
            db.commit()
