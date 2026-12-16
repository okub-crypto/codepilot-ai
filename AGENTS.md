# Agent notes

## Commands

```bash
# backend (from backend/, venv at .venv)
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/python -m pytest -q

# frontend (from frontend/)
npm run lint && npm run typecheck && npx vitest run && npm run build

# full stack
docker compose up -d --build   # app :8080, api :8000, docs :8000/docs
```

Tests use a file-backed SQLite database built by Alembic; CI also runs the
migrations against real PostgreSQL.

## Gotchas that have already caused bugs

- `Conversation.messages` is `lazy="raise"`. Load it through
  `ConversationService.messages()`; a lazy load in async code fails with an
  opaque greenlet error.
- Never nest the `db/session.py` lock. `get_session_factory()` used to take
  `_lock` and then call `get_engine()`, which takes the same lock. The first
  database request in a fresh process deadlocked the entire event loop and
  tests did not catch it because the fixtures pre-warm the engine. A cold
  start is now covered by `tests/test_db_session.py`.
- List settings are comma-separated. `enable_decoding=False` is set on
  `Settings` because pydantic-settings otherwise JSON-decodes complex fields
  before field validators run, which crashed startup on `CORS_ORIGINS=a,b`.
- Routes returning 204 need `response_model=None`, or FastAPI infers a
  response model and fails at import.
- In Docker the process runs as a non-root user. Any directory backed by a
  named volume must exist in the image owned by that user, or a fresh volume
  inherits root ownership and writes fail with EACCES.
- `REQUIRE_EMAIL_VERIFICATION` defaults to true. Tests opt out in
  `conftest.py`; the gate has its own tests in `test_verification_gate.py`.

## Conventions

- Routers stay thin: validation in schemas, logic in services, ownership
  checks in the service layer.
- Cross-user access returns 404, never 403, so ids cannot be probed.
- The LLM provider is the only network boundary and the only test double.

## Gotchas added in later phases

- `backend/pytest.ini` registers a `sandbox` marker. Tests marked `sandbox`
  start real containers and need the Docker daemon; the CI job and local runs
  without docker access should use `pytest -m "not sandbox"`.
- The sandbox tests may need `sg docker -c "..."` if the current user is not in
  the `docker` group.
- Billing is disabled unless `BILLING_PROVIDER=stripe`. Tests use
  `set_provider_override()` rather than patching settings.
- Plan limits live in `app/services/billing/plans.py`. Tighten them in a test
  with `monkeypatch.setitem(plans.PLANS, PlanTier.FREE, replace(plan, ...))`.
- Frontend routes are lazy-loaded; a new page must be registered in
  `src/App.tsx` inside the `Suspense` boundary.
- Effects that fetch must wrap the call in an async IIFE. The React Compiler
  lint rule (`react-hooks/set-state-in-effect`) rejects `void load()` directly.
