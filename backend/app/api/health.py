"""Liveness and dependency health endpoints."""

import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.connection import engine
from app.integrations.supabase import supabase_client

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/")
async def root() -> dict[str, str]:
    return {"application": settings.app_name, "status": "running", "version": "0.1.0"}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


@router.get("/health/db")
def database_health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}
    except SQLAlchemyError as exc:
        driver_error = exc.orig
        diagnostic = getattr(driver_error, "diag", None)
        sqlstate = (
            getattr(driver_error, "sqlstate", None)
            or getattr(driver_error, "pgcode", None)
            or getattr(diagnostic, "sqlstate", None)
        )
        message = str(driver_error).lower()
        if "password authentication failed" in message or "invalid password" in message:
            category = "authentication_failed"
        elif "tenant or user not found" in message or "tenant/user" in message:
            category = "pooler_tenant_or_user_not_found"
        elif "no pg_hba.conf entry" in message:
            category = "pg_hba_rejected"
        elif "could not translate host" in message or "getaddrinfo" in message:
            category = "dns_resolution_failed"
        elif "timeout" in message or "timed out" in message:
            category = "connection_timeout"
        elif "connection refused" in message:
            category = "connection_refused"
        else:
            category = "postgres_connection_failed"
        logger.error(
            "Database health check failed: exception_type=%s driver_exception_type=%s sqlstate=%s category=%s",
            type(exc).__name__,
            type(driver_error).__name__,
            sqlstate or "unavailable",
            category,
        )
        raise HTTPException(status_code=503, detail="Database connection failed") from exc


@router.get("/health/services")
async def services_health() -> dict[str, str]:
    return {
        "supabase": "configured" if supabase_client is not None else "not_configured",
        "google_api_key": "configured" if settings.google_api_key else "not_configured",
    }
