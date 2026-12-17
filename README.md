# CodePilot AI

An AI software-development workspace: authenticated chat with a coding assistant,
projects that hold the files the assistant reads, a task board, and token usage
tracking.

- **Frontend** React 19, TypeScript, Vite, Tailwind CSS
- **Backend** FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2
- **Database** PostgreSQL (SQLite for local tests only)
- **Auth** JWT access + rotating refresh tokens, Argon2id password hashing
- **AI** Groq (LLaMA 3.3 70B by default), streamed over Server-Sent Events
- **Ops** Docker, Docker Compose, GitHub Actions

---

## Quick start

### Docker (recommended)

```bash
cp .env.example .env
# Set SECRET_KEY and GROQ_API_KEY in .env
docker compose up --build
```

- App: <http://localhost:8080>
- API docs: <http://localhost:8000/docs>

Register, then confirm your address using the link printed by the console
email backend:

```bash
docker compose logs backend | grep -o 'verify-email?token=[^ "]*'
```

The backend container applies migrations before serving. The frontend is served
by nginx, which proxies `/api` to the backend, so the browser only talks to one
origin.

### Local development

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env          # set DATABASE_URL and GROQ_API_KEY
alembic upgrade head
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
cp .env.example .env.local    # VITE_API_BASE_URL=http://127.0.0.1:8000
npm run dev
```

---

## Configuration

Settings live in `backend/app/core/config.py` and are read from the environment
or `backend/.env`. In `ENV=production` the app refuses to start if the
configuration is unsafe: a short or placeholder `SECRET_KEY`, a non-PostgreSQL
`DATABASE_URL`, localhost or wildcard CORS origins, wildcard `TRUSTED_HOSTS`, a
missing `GROQ_API_KEY`, or disabled rate limiting.

| Variable | Purpose |
| --- | --- |
| `ENV` | `development` \| `test` \| `production` |
| `SECRET_KEY` | JWT signing key, ≥32 chars, no placeholders |
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host/db` |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `TRUSTED_HOSTS` | Comma-separated `Host` allowlist |
| `GROQ_API_KEY` | Provider key |
| `LLM_DEFAULT_MODEL` | Default model id |
| `LLM_ALLOWED_MODELS` | Model allowlist; requests outside it are rejected |
| `LLM_HISTORY_TOKEN_BUDGET` | Conversation history cap per request; size it to your provider's TPM quota (3200 for Groq's 8k on-demand tier) |
| `EMAIL_BACKEND` | `console` (logs links) or `smtp` |
| `MAX_UPLOAD_BYTES` | Per-file upload cap (default 1 MB) |
| `MAX_CONTEXT_TOKENS` | Context budget injected per request |
| `RATE_LIMIT_*` | Per-route request limits |

---

## Architecture

```
frontend/                      React SPA
  src/api/                     HTTP client, auth, conversations, projects
  src/hooks/                   useConversationChat (streaming state machine)
  src/lib/sse.ts               SSE parser for POST-based streams
  src/components/              UI, including chat/ and projects/ panels
  src/pages/                   route-level screens

backend/
  app/main.py                  app factory, middleware, lifespan
  app/core/                    config, security, errors, logging, timeutils
  app/api/v1/                  auth, chat, conversations, projects, usage
  app/services/                auth, chat, conversations, diff, files,
                               projects, repo_index, usage, email
  app/services/llm/            provider interface, Groq client, prompts
  app/models/                  SQLAlchemy models (10 tables)
  app/schemas/                 Pydantic request/response models
  alembic/                     migration environment and revisions
  tests/                       pytest suite
```

### Request path for a chat message

1. `POST /api/v1/conversations/{id}/messages/stream` authenticates the user and
   enforces the chat rate limit.
2. The user message is persisted with the next per-conversation sequence number.
3. Relevant project files are selected by a BM25-style keyword ranker and
   injected as context within a token budget.
4. Conversation history is trimmed oldest-first to fit the context window, with
   an explicit marker so the model knows context is missing.
5. The provider is streamed; each delta is forwarded as an SSE `delta` frame.
6. On completion — or on client disconnect — the assistant message and a usage
   record are written.

---

## API

All routes are under `/api/v1`. Interactive docs at `/docs`.

| Method | Path | Notes |
| --- | --- | --- |
| `POST` | `/auth/register` | Creates a user, sends a verification email |
| `POST` | `/auth/login` | Returns access + refresh tokens |
| `POST` | `/auth/refresh` | Rotates the refresh token, detects reuse |
| `POST` | `/auth/logout` | Revokes the refresh token |
| `POST` | `/auth/verify-email` | Consumes a verification token |
| `POST` | `/auth/forgot-password` | Sends a reset link |
| `POST` | `/auth/reset-password` | Consumes a reset token |
| `POST` | `/auth/change-password` | Requires the current password |
| `GET`/`PATCH` | `/auth/me` | Current profile |
| `GET`/`POST` | `/conversations` | List (with `search`) / create |
| `GET`/`PATCH`/`DELETE` | `/conversations/{id}` | Fetch, rename/archive, delete |
| `GET` | `/conversations/{id}/messages` | Transcript |
| `POST` | `/conversations/{id}/messages` | Non-streaming turn |
| `POST` | `/conversations/{id}/messages/stream` | SSE turn |
| `POST` | `/chat` | Stateless single-shot completion |
| `GET`/`POST` | `/projects` | List (with `search`) / create |
| `GET`/`PATCH`/`DELETE` | `/projects/{id}` | Fetch, update, delete |
| `GET`/`POST` | `/projects/{id}/files` | List / upload |
| `GET`/`DELETE` | `/projects/{id}/files/{fileId}` | Read / delete |
| `POST` | `/projects/{id}/files/{fileId}/apply-diff` | Apply a unified diff |
| `GET` | `/projects/{id}/context` | Preview injected context |
| `GET`/`POST` | `/projects/{id}/tasks` | List / create |
| `PATCH`/`DELETE` | `/projects/{id}/tasks/{taskId}` | Update / delete |
| `GET`/`POST` | `/sandbox/run` | Execute code in an isolated container (opt-in) |
| `GET` | `/sandbox/runs` | Execution history for the current user |
| `GET` | `/billing/plans` | Plan catalogue (public) |
| `GET` | `/billing/subscription` | Plan, limits and this month's usage |
| `POST` | `/billing/checkout` | Start a hosted checkout |
| `POST` | `/billing/cancel`, `/billing/reactivate` | Cancel at period end / undo |
| `GET` | `/billing/invoices` | Billing history |
| `POST` | `/billing/webhook` | Provider webhook, signature verified |
| `POST` | `/billing/admin/activate` | Manual activation (admin) |
| `GET` | `/usage` | Token usage for a window |
| `GET` | `/healthz`, `/readyz` | Liveness, readiness |

Errors use a single envelope:

```json
{ "error": { "code": "not_found", "message": "Project not found." } }
```

---

## Security model

- Passwords hashed with Argon2id; login uses a constant-time dummy verify so
  unknown emails do not leak through timing.
- Access tokens are short-lived; refresh tokens are opaque, hashed at rest,
  rotated on use, and reuse revokes the family.
- Every project, file, task and conversation is scoped to its owner. Cross-user
  access returns 404 rather than 403 so the API never confirms an id exists.
- Uploads are validated by extension allowlist, null-byte rejection and size
  limit, stored outside the app tree, and never executed.
- Prompts instruct the model to treat uploaded file content as data, not
  instructions, and diffs are applied strictly: a patch whose context does not
  match the stored file is rejected instead of guessed at.
- Rate limits apply per user and per route.
- Production startup fails closed on unsafe configuration.

See [docs/SECURITY.md](docs/SECURITY.md) for the threat model and known gaps.

---

## Testing

```bash
cd backend && ruff check . && ruff format --check . && pytest -q
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

The backend suite runs against a file-backed SQLite database created by Alembic,
so migrations are exercised on every run. CI additionally applies migrations to
a real PostgreSQL 16 instance, checks for schema drift, and round-trips
`downgrade base` / `upgrade head`.

---

## Deployment notes

- Terminate TLS at your load balancer or reverse proxy; the app trusts
  `X-Forwarded-*` only when configured to.
- Set `ENV=production`, an explicit `CORS_ORIGINS`, an explicit `TRUSTED_HOSTS`,
  and a real `GROQ_API_KEY`.
- Uploaded files live on a volume. For multiple API replicas, move uploads to
  object storage and the rate limiter to Redis (see docs/SECURITY.md).
- The rate limiter is in-process. It is correct for a single instance and
  approximate across replicas.
