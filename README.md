# PILS

PILS (Personalized Intelligence Learning System) is a modular learning workspace with a FastAPI backend and a React + TypeScript frontend.

## Current application

The frontend uses Supabase Auth with Google OAuth/PKCE and has Learner Profile, Learning Goals, Learning History, Context Preview, and AI Assistant workspaces. The FastAPI API verifies the Supabase access token, derives ownership from the token, and uses SQLAlchemy with Psycopg 3 to connect to Supabase PostgreSQL. Context retrieval assembles the saved profile, active goals, and recent learning sessions into a bounded packet with source references. The Assistant service passes this packet to the configured Groq chat model and returns the answer with the actual context sources used; it does not persist chat history.

## Local startup

1. From the repository root, install backend dependencies and test tools: `uv sync --group dev`.
2. Start the API in one terminal: `uv run python main.py` (http://127.0.0.1:8001).
3. In another terminal: `cd frontend`, then `npm install` once and `npm run dev` (http://127.0.0.1:5173).
4. Sign in using the existing Supabase Google OAuth configuration.

The backend reads `backend/.env`; Vite explicitly reads browser-safe values from `frontend/.env.local`. Keep both private. Never put `DATABASE_URL`, `SUPABASE_SECRET_KEY`, or provider credentials in a `VITE_*` variable. Environment validation reports configuration presence and structural checks without printing secret values: `uv run --directory backend python -m app.core.validate_env`.

## Database migrations

Alembic is configured in root `alembic.ini`, with scripts under `backend/migrations`. To inspect current migration state use `uv run alembic -c alembic.ini current`; apply additive migrations with `uv run alembic -c alembic.ini upgrade head`; check for schema drift with `uv run alembic -c alembic.ini check`. Review every generated migration before applying it. Migrations must not recreate or drop existing learner data.

Current revisions add `learning_goals`, `learner_profiles`, and `learning_sessions`. Supabase owns the referenced `auth.users` table; Alembic excludes it from application migrations.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health`, `/health/db`, `/health/services` | Liveness and dependency health checks. |
| GET/POST | `/api/goals` | List or create the authenticated learner's goals. |
| GET/PATCH/DELETE | `/api/goals/{goal_id}` | Read, update, or remove one owned goal. |
| GET/PUT/PATCH | `/api/learner/profile` | Read or save the authenticated learner's profile. |
| GET/POST | `/api/learning/sessions` | Page through or record learning sessions. |
| GET/PATCH/DELETE | `/api/learning/sessions/{session_id}` | Read, update, or delete one owned session. |
| POST | `/api/context/retrieve` | Generate a bounded packet from selected learner information. |
| POST | `/api/assistant/respond` | Generate a context-aware study answer using the configured Groq provider. |

All learner endpoints require `Authorization: Bearer <Supabase access token>`. API docs are at `http://127.0.0.1:8001/docs` while the backend is running.

## Checks

- Backend tests: `uv run --group dev pytest backend/tests -q`.
- Frontend production build: `cd frontend; npm run build`.
- Frontend lint: `cd frontend; npm run lint`.

The server reads the existing `GROQ_API_KEY`, `DEFAULT_LLM_PROVIDER`, `DEFAULT_LLM_MODEL`, and `LLM_REQUEST_TIMEOUT` settings from `backend/.env`. Keep these on the backend only; the browser receives only the answer and provenance metadata. The Groq adapter uses the installed SDK timeout and chat completion API. To change provider configuration, update the existing backend environment entries locally and restart FastAPI; do not put keys in frontend settings or commit `.env` files. The assistant returns 503 if provider configuration is missing, 502 for provider errors, and 504 for timeouts. It does not store full conversations.

The V0.1 vector-store setting is Supabase pgvector, but embedding generation and semantic retrieval are deferred. Legacy Qdrant names may remain in a private local env file; they are not active application settings. Google sign-in and the Supabase browser client are already configured; do not add provider secrets to frontend configuration.
