# PILS

PILS (Personalized Intelligence Learning System) is a modular learning workspace with a FastAPI backend and a React + TypeScript frontend.

## Development

The backend loads settings from the existing `backend/.env`; keep that file private. The frontend uses `frontend/.env.local` for browser-safe settings only. Never place `SUPABASE_SECRET_KEY`, `DATABASE_URL`, or other server credentials in a `VITE_*` variable.

Start the API from the repository root with `python main.py`, or run `uvicorn app.main:app --app-dir backend --reload --port 8001`. Start the web app from `frontend` with `npm run dev`. The Vite development server proxies `/api/*` to `http://127.0.0.1:8001`.

The API provides `GET /health` for liveness, `GET /health/db` for a live PostgreSQL query, and `GET /health/services` for configuration presence. API documentation is available at `/docs` while the backend runs.

## Database migrations

Alembic is configured in `alembic.ini`, with migration scripts under `backend/migrations`. Add SQLAlchemy models under `backend/app/models`, import their metadata from `backend/app/database/base.py`, then generate and apply migrations with `alembic revision --autogenerate -m "describe change"` and `alembic upgrade head`.

## Environment variables

Existing backend values are read from `backend/.env`. The following existing names are used by the setup:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Supabase PostgreSQL connection string used by SQLAlchemy and Alembic. |
| `SUPABASE_URL` | Supabase project URL. |
| `SUPABASE_SECRET_KEY` | Server-only key used to initialize the backend Supabase client. |
| `APP_NAME`, `APP_ENV`, `DEBUG` | Application identity and runtime mode. |
| `FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS` | Frontend origin, API origin, and comma-separated CORS allowlist. |
| `GOOGLE_API_KEY` | Existing Google API key. This is not a Google OAuth client ID. |
| `GROQ_API_KEY` | Existing Groq model credential. |
| `VECTOR_STORE_PROVIDER` | V0.1 vector store; set to `pgvector` on Supabase. |
| `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | Embedding configuration. `all-MiniLM-L6-v2` produces 384-dimensional vectors. |

Qdrant values from the original environment are retained in the root `.env` as inactive legacy values; the backend no longer loads or uses them. The active V0.1 store is Supabase pgvector.

Vite explicitly reads frontend env files from the `frontend` directory. `frontend/.env.local` contains `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_PUBLISHABLE_KEY`. The publishable key is public and distinct from `SUPABASE_SECRET_KEY`; never copy the server secret into a `VITE_*` variable. Obtain the publishable key from the Supabase project settings before enabling browser auth.

## Google sign-in

The React client in `frontend/src/lib/supabase.ts` uses Supabase Auth with PKCE, stores sessions in browser local storage, and exchanges the callback code at `/auth/callback`. After a successful OAuth redirect, PILS displays the authenticated Supabase profile and provides sign-out. Add `http://localhost:5173/auth/callback` to the Supabase Auth redirect allowlist and configure the Google provider in the Supabase dashboard. A user is added to Supabase Authentication only after an actual Google sign-in completes.

Google sign-in is not configured by a Google API key alone. To enable it, create an OAuth client in Google Cloud and configure the Google provider in the Supabase project dashboard. Keep the OAuth client secret in the provider configuration; browser code should use Supabase OAuth rather than receive a Google client secret.
