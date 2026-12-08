"""Verify Supabase access tokens and resolve the authenticated user."""

from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from supabase_auth.errors import AuthError

from app.core.config import settings
from app.integrations.supabase import get_supabase_client

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    if not settings.supabase_url:
        raise RuntimeError("Supabase URL is not configured")
    base_url = settings.supabase_url.rstrip("/")
    return PyJWKClient(f"{base_url}/auth/v1/.well-known/jwks.json", timeout=5, cache_keys=True)


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UUID:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="A bearer access token is required", headers={"WWW-Authenticate": "Bearer"})
    token = credentials.credentials
    if not settings.supabase_url:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    try:
        header = jwt.get_unverified_header(token)
        algorithm = header.get("alg")
        if algorithm == "HS256":
            # Legacy Supabase projects use a symmetric JWT secret. Delegate signature and
            # claim validation to Supabase Auth rather than exposing that secret to this API.
            client = get_supabase_client()
            if client is None:
                raise RuntimeError("Supabase server credentials are not configured")
            user = client.auth.get_user(token).user
            if user is None:
                raise _unauthorized()
            user_id = UUID(str(user.id))
        else:
            if algorithm not in {"ES256", "RS256"}:
                raise _unauthorized()
            signing_key = _jwks_client().get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=[algorithm],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["exp", "iat", "iss", "sub", "aud"]},
            )
            if claims.get("role") != "authenticated":
                raise _unauthorized()
            user_id = UUID(claims["sub"])
        return user_id
    except HTTPException:
        raise
    except (jwt.PyJWTError, AuthError, ValueError, KeyError, TypeError) as exc:
        raise _unauthorized() from exc
    except RuntimeError as exc:
        if "not configured" in str(exc).lower():
            raise HTTPException(status_code=503, detail="Authentication is not configured") from exc
        raise _unauthorized() from exc
