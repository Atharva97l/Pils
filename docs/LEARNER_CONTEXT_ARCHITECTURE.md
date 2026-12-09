# PILS Learner Context Engine

**Status:** V0.1 learner context, Groq study assistant, and PILS Companion MCP implemented (updated December 9, 2026)
**Demo target:** December 11, 2026
**Scope:** Architecture and current implementation map for the learner context engine.

## 1. Current implementation

PILS already has the foundations this design should extend:

- **Identity:** React uses Supabase Auth with Google OAuth and PKCE in `frontend/src/lib/supabase.ts`. FastAPI verifies Supabase access tokens in `backend/app/core/auth.py` and supplies the verified Supabase user UUID to protected routes. Request bodies must never choose the owner.
- **Goals:** `learning_goals` is an existing, migrated, user-owned table. Its route, Pydantic schemas, and service are in `backend/app/api/goals.py`, `backend/app/schemas/learning_goal.py`, and `backend/app/services/learning_goals.py`. Context retrieval should query this table rather than copy goals into a new table.
- **Persistence:** SQLAlchemy models share `Base`; migrations live under `backend/migrations`. `auth.users` is Supabase-managed and represented in SQLAlchemy metadata only to resolve the foreign key; Alembic excludes that external table.
- **Application shape:** FastAPI routers call service functions, which use SQLAlchemy sessions. The React app calls the API with the active Supabase access token.
- **Implemented in V0.1:** Learner Profiles (`backend/app/api/learner.py` and `backend/app/services/learner_profiles.py`), Learning Goals (`backend/app/api/goals.py`), Learning History (`backend/app/api/learning.py` and `backend/app/services/learning_history.py`), bounded context retrieval (`backend/app/api/context.py` and `backend/app/services/context.py`), and a context-aware study assistant (`backend/app/api/assistant.py` and `backend/app/services/assistant.py`). These use verified Supabase JWT identity and owner-scoped SQLAlchemy queries. The React app includes Profile, Goals, History, Context Preview, and Assistant workspaces.
- **Implemented in Task 05:** PILS Companion exposes bounded context retrieval and explicit learning-summary capture over Streamable HTTP MCP. `learner_knowledge_observations` keeps append-only, evidence-backed proficiency estimates linked to their source session. MCP users authorize with per-user OAuth 2.1 / PKCE tokens; REST Supabase JWT authentication is unchanged.
- **Still proposed/deferred:** Observation review/correction UI, RAG ingestion, embedding generation and semantic retrieval, additional provider adapters, agents, workflows, and scheduling. Groq is the active LLM provider; pgvector is enabled but there is no embedding table or semantic search path.

The design below retains this modular shape. It does not add an agent framework, a second identity system, or a second goals store.

## 2. Architecture

Use a small **Learner Context Service** as the shared domain boundary. The Assistant service obtains one bounded packet from the existing ContextService and sends it to a provider through the provider-neutral `LLMProvider` protocol (`backend/app/llm/protocol.py`). The Groq adapter is in `backend/app/llm/groq_provider.py`; selection and credential checks are in `backend/app/llm/factory.py`. Future MCP tools and scheduled jobs should call the same domain services. Provider adapters do not query SQLAlchemy models directly.

```mermaid
flowchart LR
    Learner[ Learner in React ] -->|Supabase OAuth session| API[ FastAPI API ]
    API --> Auth[ Verify access token and derive user UUID ]
    Auth --> Routes[ Profile, goals, learning, context routes ]
    Routes --> Services[ Domain services and context assembler ]
    Routes --> Assistant[ AssistantService ]
    Assistant -->|ContextService once per request| Services
    Services --> DB[(Supabase PostgreSQL: profiles, goals, sessions, observations)]
    Services -. Stage B: scoped semantic search .-> Vector[(pgvector context embeddings)]
    Services --> Packet[ Bounded ContextPacket with provenance ]
    Assistant --> Groq[ Groq adapter ]
    Groq --> Model[ Configured Groq chat model ]
    Packet --> Providers[ LLM provider adapters ]
    Providers --> Host[ Host models: ChatGPT, Gemini, others ]
    Providers --> Standalone[ PILS background agents ]
    MCP[MCP get context / save summary] -->|OAuth 2.1 user identity| Services
    Scheduler[Scheduler, future] -. scoped job per learner .-> Services
    Standalone -. proposes observations .-> Services
    Services -. user review and corrections .-> Learner
```

**Trust boundaries:** Supabase OAuth establishes identity; FastAPI authorizes each request; services enforce owner-scoped access; PostgreSQL stores canonical records; the context assembler applies relevance and size limits before anything is sent to a model. Model output is untrusted input and cannot silently become a confirmed learner fact.

## 3. Proposed database design

All PILS-owned records use UUID primary keys, `created_at`/`updated_at` timestamps where appropriate, and a `user_id` foreign key to `auth.users.id` with `ON DELETE CASCADE`. The user foreign key is a real database constraint, but Supabase owns the referenced table and its lifecycle. Each query still includes the authenticated `user_id`.

### Existing tables to reuse

| Table | Purpose and important fields | Relationships and indexes |
| --- | --- | --- |
| `auth.users` (Supabase-owned) | Authentication identity and UUID. Do not mirror email, provider tokens, or auth metadata without a specific product need. | Parent of every learner-owned row. |
| `learning_goals` (existing) | Goal title, description, target date, status, timestamps. This is the canonical goal record. | `user_id → auth.users.id`; current indexes cover user plus creation time and user plus status. Context assembly selects a user's active goals. |

### Tables proposed for the context engine

| Table | Purpose and important fields | Relationships, constraints, and indexes | Why it is needed |
| --- | --- | --- | --- |
| `learner_profiles` (implemented) | One editable profile per learner: `user_id` primary key, optional `background`, optional `experience_level`, a validated `preferences` JSON object, timestamps. Preferences should describe user-stated choices such as pace, explanation depth, preferred formats, or accessibility needs. | `user_id` is both PK and FK to `auth.users.id` with cascade delete. Check `experience_level` against supported values. Validate JSON keys and value shapes in Pydantic; do not accept arbitrary unbounded JSON. | Stores relatively stable, explicit profile data without copying Supabase identity or duplicating goals. Interests and objectives that change over time belong in goals or observations. |
| `learning_sessions` (implemented) | A learning event: `id`, `user_id`, title, `started_at`, optional `ended_at`, summary, notes, source (`manual` or trusted server-side `PILS`), timestamps. | FK to `auth.users`; check end time is not before start, source is supported, and summary/notes meet size limits. Index `(user_id, started_at)` and `(user_id, source, started_at)` for scoped recent retrieval. | Provides an auditable timeline of what the learner says they studied or what an authorized PILS feature recorded. It is not itself proof of mastery. |
| `learner_knowledge_observations` (implemented) | Append-only evidence about a topic: level, bounded confidence, concise evidence, evidence type, source (`chatgpt` or `user`), source session, observation and audit timestamps. | FK to `auth.users`; composite owner/session FK to `(learning_sessions.user_id, learning_sessions.id)`. Checks constrain level, evidence type, source, and confidence. Indexes cover `(user_id, topic, observed_at)`, `(user_id, observed_at)`, and `(user_id, source_session_id)`. | Preserves assessment history without overwriting earlier evidence; distinguishes assistant introduction/discussion from independent learner explanation or problem solving. |
| `companion_oauth_clients`, `companion_authorization_requests`, `companion_authorization_codes`, `companion_oauth_tokens` (implemented) | DCR client metadata, short-lived consent requests/codes, and per-user access/refresh token hashes with scopes, resource, expiry, revocation, and last-use time. | Tokens and codes reference `auth.users`; random code/token values are returned once and only SHA-256 hashes are persisted. MCP tool queries derive owner from verified OAuth token subject. | Authenticates each external MCP client without sharing a global credential or exposing Supabase service credentials. |
| `learner_context_items` (proposed) | Structured facts and observations: `id`, `user_id`, `kind`, `subject`, `value` (bounded JSONB), `source_kind`, optional `source_session_id`, source detail/reference, `confidence`, `review_state`, `observed_at`, optional `valid_until`, optional `supersedes_id`, timestamps. Example kinds include `interest`, `preference`, `topic_studied`, `strength`, `knowledge_gap`, `project`, and `learning_fact`. | FK to `auth.users`; optional session FK and self-FK for supersession. Add unique `(user_id, id)` for owner-safe composite references from derived tables. Check confidence is in `[0,1]`; constrain source and review-state values. Index `(user_id, review_state, observed_at DESC)` and `(user_id, kind, subject)`. Service code verifies that any referenced session or superseded item belongs to the same user. | Preserves provenance and change history for information that does not fit a fixed profile field or a goal. It distinguishes explicit, observed, and inferred information rather than flattening them into “facts.” |
| `learner_context_embeddings` (Stage B) | Derived semantic representation: `context_item_id`, `user_id`, model identifier, content hash, `vector(384)`, and `created_at`. Recompute when source text changes. | Composite FK `(user_id, context_item_id)` to a unique `(user_id, id)` on `learner_context_items`, `ON DELETE CASCADE`; unique `(context_item_id, model)`. B-tree on `user_id`; HNSW cosine index on the vector when volume warrants it. | Enables semantic retrieval without replacing canonical facts or storing duplicate history as vectors. User ID is present so every vector query can filter by tenant. |

### Later table, only when resources need their own lifecycle

Add `learning_resources` when the product needs multiple links/files per session, resource-level notes, or ingestion status. It can hold `id`, `user_id`, optional `session_id`, title, URL or storage reference, media type, notes, and timestamps. Index by `(user_id, session_id)` and `(user_id, created_at DESC)`. Do not create it solely to support embeddings; first confirm that session notes and a single optional reference are insufficient for the demo.

### Relational data versus embeddings

Keep identity, goals, profile fields, session times, observation state, provenance, confidence, and ownership in relational columns. They need validation, joins, filtering, sorting, updates, and precise access control. JSONB is appropriate for a small validated preferences object and bounded observation values, not as a replacement for the schema.

Embeddings are derived indexes, not truth. In Stage B, embed selected, useful context items (and later resource chunks) in Supabase pgvector. Store the model name and content hash so a model change or edit can trigger re-embedding. Do not embed every profile field, every goal, or the full history by default. The configured `all-MiniLM-L6-v2` model is 384 dimensions, which matches the current dimension setting; no embedding generation or vector column currently exists.

For a small per-user corpus, begin with exact similarity search and an explicit `user_id` predicate. If using a global HNSW index later, test filtered recall and latency: vector filtering can leave too few candidates for a user. Consider iterative scans or partitioning only after measurement. Never rely on the vector index itself for tenant isolation.

## 4. Memory lifecycle

Every stored item carries **who it belongs to, what it says, where it came from, when it was observed, and how certain/reviewed it is**.

1. **Capture with provenance.** An explicit profile edit or learner statement is marked `explicit_user` and is confirmed as a statement of preference/fact by the learner. A completed PILS activity or manually logged session is `learning_activity`; record only the event that actually happened. An AI assessment is `ai_inference`, with its evidence and confidence, and starts as `proposed`.
2. **Validate before storage.** Pydantic schemas constrain fields, sizes, enumerations, and timestamps. Resolve `user_id` only from the verified token. Check ownership of linked sessions and source items in the service. Never accept an arbitrary `user_id` from the browser, an LLM, an MCP argument, or a scheduled job payload.
3. **Store source records first.** Persist the profile, goal, session, or observation in PostgreSQL. Inference remains a proposal until the learner confirms it. A model response such as “strong in algebra” is not silently promoted to a durable fact.
4. **Update without erasing provenance.** Ordinary profile fields may be edited in place with `updated_at`. For observations, create a corrected item with `supersedes_id` and mark the prior item `superseded`; record accept/reject decisions and reviewer timestamps. Avoid keeping redundant “current state” copies unless performance measurements justify a derived table.
5. **Retrieve narrowly.** The context assembler selects only relevant profile fields, active goals, a bounded number of recent sessions, and confirmed/eligible observations. It returns a compact `ContextPacket` with source IDs, source kind, observed time, confidence/review status, and a size budget. Semantic retrieval is an optional Stage B candidate selector.
6. **Correct, expire, and delete.** The learner can edit profile data, correct or reject observations, and delete sessions/context items. Ephemeral observations may have `valid_until`; a background expiry job is deferred. User deletion cascades to all owned rows and embeddings. Do not retain copied prompt history or deleted vector content outside that cascade without an explicit retention requirement.

Represent the three information classes distinctly:

| Class | Examples | Default handling |
| --- | --- | --- |
| Explicit | Learner says “I prefer short examples” or edits background. | Store as confirmed, user-editable profile/context data with source `explicit_user`. |
| Observed | A session is logged; a learner completes a practice activity. | Store the event and evidence. Do not infer mastery merely from attendance or completion. |
| Inferred | Model estimates confidence, strength, or a knowledge gap. | Store as `proposed` with evidence and confidence. Ask the learner to confirm, correct, or reject before using as a stable fact. |

## 5. Retrieval and AI service boundaries

### Context packet

Use a provider-neutral structure such as:

```json
{
  "purpose": "prepare a short review plan",
  "profile": { "experience_level": "beginner", "preferences": { "pace": "short sessions" } },
  "active_goals": [{ "id": "…", "title": "…", "target_date": null }],
  "recent_learning": [{ "source_id": "…", "summary": "…", "observed_at": "…" }],
  "knowledge_observations": [{ "source_id": "…", "topic": "…", "evidence_type": "learner_explained_independently", "confidence": 0.8 }],
  "confirmed_context": [{ "source_id": "…", "kind": "preference", "value": "…", "source_kind": "explicit_user" }],
  "proposed_observations": []
}
```

Only include proposed observations when the caller explicitly requests them, and label them clearly. Exclude sensitive or irrelevant profile fields. Keep a token/character budget and return source references so output can be explained and corrected.

### API boundaries

All routes require the existing Supabase bearer token. The server obtains `user_id` from `get_current_user_id`; no route accepts it as a caller-controlled filter.

| Operation | Proposed route | Behavior |
| --- | --- | --- |
| Read profile | `GET /api/learner/profile` | Return the signed-in learner's profile or an empty/default representation. |
| Create/update profile | `PUT /api/learner/profile` or `PATCH /api/learner/profile` | Validate explicit profile fields and upsert/update only the caller's row. |
| Record session | `POST /api/learning/sessions` | Save learner-provided or authorized activity data; source is validated and server-controlled where applicable. |
| Read session history | `GET /api/learning/sessions?limit=…&before=…` | Paginate using `(user_id, started_at)`; cap the page size. |
| Read one session | `GET /api/learning/sessions/{session_id}` | Query by both `session_id` and authenticated `user_id`; return 404 for another user's row. |
| Record observation | PILS Companion `save_learning_summary` | Persists validated evidence linked to a saved learning session. Independent evidence is distinguished from introduction/discussion; assistant-only explanation cannot support mastery. |
| Review/correct observation | `PATCH /api/context/observations/{id}/review` and `POST /api/context/observations/{id}/corrections` | Confirm/reject or append a superseding correction. Check ownership in every operation. |
| Retrieve context | `POST /api/context/retrieve` | Accept task/purpose, requested sections, and budget; return a compact, provenance-bearing packet for this user. |
| Semantic search (Stage B) | `POST /api/context/search` | Search only eligible items for the authenticated user, optionally combining structured filters and vector similarity. |

Keep the current `/api/goals` API and its service as the source of goal data. The context assembler calls the goals service or a shared query layer; it does not maintain another `goals` table or copy goal records into memory.

### One domain layer for every model and agent

Put profile, session, observation, and retrieval behavior in services, with narrow interfaces such as `ProfileService`, `LearningHistoryService`, `ObservationService`, and `ContextService`. Routes do validation/HTTP mapping; services do ownership-aware business rules and persistence; provider adapters accept a `ContextPacket` and invoke a model. Groq or another model can be selected behind a provider interface without moving memory rules into prompts.

- **Host-model integrations:** ChatGPT, Gemini, or another host requests a context packet for a user-approved task. PILS returns only the scoped packet; the host remains responsible for its own generation. Future adapters should use an explicit delegated user grant and narrowly scoped access.
- **Standalone/background agents:** A future agent receives a user-scoped job identity, asks `ContextService` for a bounded packet, and submits proposed observations through `ObservationService`. It does not connect directly to PostgreSQL or get a global bypass token.
- **PILS Companion MCP:** `get_learner_context` and `save_learning_summary` call the existing ContextService and learning-history service. MCP is a transport/interface, not a second source of business logic. OAuth 2.1/PKCE binds each token to the user who approved it; tool arguments never select an owner.
- **Scheduled jobs:** A scheduler stores a job and owner, then invokes the same services in a per-user execution context. Do not add a scheduler or autonomous workflow to the December 11 demo.

## 6. Security and ownership

1. Keep Supabase JWT verification in the existing FastAPI dependency. Every service method that touches learner data receives the verified UUID explicitly.
2. Scope reads, updates, and deletes in SQL predicates, e.g. `WHERE id = :id AND user_id = :verified_user_id`. Return 404 for foreign records to avoid confirming their existence.
3. Enforce `user_id → auth.users.id` and session/context relationships with PostgreSQL constraints where practical. Ensure service code validates same-owner links; a foreign key on a global UUID alone does not prove tenant ownership.
4. The current SQLAlchemy pooler connection uses a server database role; do not assume PostgreSQL RLS will enforce Supabase user claims automatically. The current API must enforce ownership. If adding RLS later, set claims/role transaction-locally on every pooled connection, use a role that does not bypass RLS, and integration-test two users against the actual pooler role. Never weaken current query scoping when adding RLS.
5. Do not return service keys or database credentials to React. Do not log bearer tokens, full prompts, or sensitive context by default. Redact source text from error logs.
6. Treat learner notes and retrieved documents as untrusted text. Delimit them as data, retain provenance, and do not allow text inside a memory to override system or security instructions.
7. Apply per-user rate/size limits to session notes and context retrieval. Keep context packet contents minimal for each task and model destination.

## 7. MVP roadmap for the December 11 demo

### A. Minimum viable learner context

Aim for one end-to-end demonstration: edit learner preferences, record a session, preview the compact context assembled from the profile, existing active goals, recent sessions and evidence observations, then connect ChatGPT to retrieve context and save a summary only on explicit request. The profile, goals, sessions, context preview, Groq assistant and two-tool PILS Companion slices are implemented; the test suite and migrations verify backend ownership and persistence. Run the full signed-in flow before presenting.

| When | Slice | Deliverable |
| --- | --- | --- |
| Dec 8 | Profile foundation | Implemented: additive `learner_profiles` migration, SQLAlchemy model, Pydantic schemas, owner-scoped endpoints, React editor, and regression tests. |
| Dec 9 | Learning history and PILS Companion | Implemented: additive session/observation/OAuth migration, owner-scoped service calls, Streamable HTTP MCP tools, OAuth 2.1/PKCE consent and revocation, integration settings, and transaction-scoped persistence tests. |
| Dec 10 | Context assembly | Implemented: deterministic `ContextService` selects profile, active goals from the existing goal table, bounded recent sessions and knowledge observations; Context Preview displays the actual response and sources. |
| Dec 11 | Demo hardening | Remaining: run the interactive ChatGPT connection against the deployed HTTPS endpoint or supported tunnel if account permissions allow; then verify retrieve/save in the intended workspace and prepare learner-provided demo content. No background workers or vector model calls. |

If time slips, demo the existing profile + goals + context preview plus a local MCP Inspector connection. Native ChatGPT account and endpoint availability is a separate deployment check.

**Next implementation slice:** learner review and correction of historical knowledge observations, after verifying the December 11 end-to-end demo. RAG, embeddings, MCP extensions, and agents remain deferred.

### B. Next-stage RAG and semantic retrieval

After the demo, add resources/notes ingestion, chunking, embeddings in Supabase pgvector, model/hash versioning, re-embedding, and `POST /api/context/search`. Start with a small evaluation set and per-user filters; cite source IDs and keep retrieval bounded. Compare semantic candidates with simple recency/goal/topic filters. Add embeddings only where they improve a measured task. Do not put the entire history into every prompt.

### C. Future MCP and autonomous agents

Expose context and learning operations as authenticated MCP tools over the existing services. Add user delegation/consent and audit records before third-party clients access personal context. Introduce a scheduler/queue only when there is a concrete recurring task, with per-user execution scopes, idempotency, retry limits, and review for inferred updates. Keep agent plans, tools, and provider selection outside the canonical learner tables.

## 8. Trade-offs and deferred work

- **No vector retrieval in the demo:** profile, goals, and recent sessions are already structured and small. SQL filtering is easier to validate and safer than premature embeddings.
- **No separate learner-goal copy:** the existing goals API/table remains canonical; context assembly selects relevant goals when requested.
- **Profile preferences use validated JSONB initially:** this permits a few user-editable choices without a migration for each preference. Promote fields to columns/tables when they need constraints, analytics, or joins.
- **Observation proposals keep uncertainty visible:** confidence is evidence metadata, not an automatic truth threshold. User review is required before an inference becomes stable context.
- **No full conversation archive by default:** save only learner-approved facts, session summaries, and relevant sources. A future product requirement can define retention and export controls.
- **No RLS claim today:** server-side ownership predicates remain the effective control under the current database connection role. RLS is a separate hardening project with pooler/role verification.
- **No provider-specific memory logic:** adding ChatGPT, Gemini, Groq, MCP, or a scheduler should not change ownership or persistence rules.
- **No elaborate ontology or graph database:** begin with typed, indexed PostgreSQL rows. Add richer relationships only when a real query cannot be expressed cleanly with these tables.
