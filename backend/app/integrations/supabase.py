"""Optional server-side Supabase client, initialized from backend/.env."""

from functools import lru_cache

from supabase import Client, create_client

from app.core.config import settings


@lru_cache
def get_supabase_client() -> Client | None:
    if not settings.supabase_url or not settings.supabase_secret_key:
        return None
    return create_client(settings.supabase_url, settings.supabase_secret_key)


supabase_client = get_supabase_client()
