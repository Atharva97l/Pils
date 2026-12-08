"""SQLAlchemy engine configured for the existing Supabase PostgreSQL URL."""

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


def _database_url() -> str:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured in backend/.env")
    try:
        url = make_url(settings.database_url.strip())
    except ArgumentError as exc:
        raise RuntimeError("DATABASE_URL is invalid") from exc
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername == "postgresql+psycopg2":
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("DATABASE_URL must use PostgreSQL with Psycopg 3")
    return url.render_as_string(hide_password=False)


engine = create_engine(
    _database_url(),
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"connect_timeout": 10},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """Yield one database session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
