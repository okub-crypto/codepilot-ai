# Development guide

## Layout

- `backend/` FastAPI service. `app/api/v1/` holds routers; business logic lives
  in `app/services/`; `app/models/` holds SQLAlchemy models.
- `frontend/` React SPA. `src/api/` wraps HTTP; `src/hooks/` holds stateful
  logic; `src/components/` and `src/pages/` hold presentation.

## Rules of the codebase

1. **Routers stay thin.** Validation in schemas, logic in services, persistence
   in models.
2. **Ownership is checked in the service layer**, not the router, so no route can
   forget it.
3. **Never lazy-load a relationship in an async request.** `Conversation.messages`
   is `lazy="raise"` on purpose; load it explicitly through the service. A lazy
   load inside async code fails with an opaque greenlet error.
4. **Schemas that add fields the ORM does not have** are built from the base
   schema plus explicit values, never `model_validate(orm_object)`.
5. **204 responses need `response_model=None`**, otherwise FastAPI infers a
   response model and refuses the route at import time.
6. **The provider boundary is the only place that does network I/O.** Everything
   else is testable without mocks.

## Adding a migration

```bash
cd backend
alembic revision --autogenerate -m "describe the change"
# review the generated file - autogenerate is a draft, not an answer
alembic upgrade head
alembic check            # asserts the models and migrations agree
```

Commit the migration with the model change in the same commit.

## Testing

- Backend: `pytest -q` from `backend/`. Tests use a file-backed SQLite database
  created by Alembic, so migrations run on every test session.
- Frontend: `npm test` from `frontend/` (Vitest + Testing Library).
- Prefer testing real code paths. The only test double is the LLM provider,
  because it is a network boundary.

## Adding an endpoint

1. Add request/response schemas in `app/schemas/`.
2. Add the operation to the relevant service, including the ownership check.
3. Add the route in `app/api/v1/`, wiring `CurrentUser` / `VerifiedUser` and
   `rate_limit` where abuse is possible.
4. Add tests: happy path, validation failure, and cross-user access.
5. Run `ruff check . && ruff format --check . && pytest -q`.

## Frontend conventions

- State that belongs to one conversation lives in `useConversationChat`, not in
  page components.
- Reset per-conversation state during render (React's documented pattern) rather
  than in an effect; the ESLint config enforces this.
- Streaming goes through `src/lib/sse.ts`; do not hand-roll parsing in a
  component.
