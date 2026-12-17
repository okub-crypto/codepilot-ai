# Deployment

The frontend and backend deploy separately. The frontend is a static build and
fits any CDN host. The backend is a stateful API and does not fit a serverless
runtime (see below).

## Frontend: Vercel

1. Import `okub-crypto/codepilot-ai` in Vercel and set **Root Directory** to
   `frontend`. `frontend/vercel.json` supplies the framework preset, build
   command and the SPA rewrite that keeps deep links working.
2. Set the production environment variable (Project → Settings → Environment
   Variables → Production):

   | Name | Value |
   | --- | --- |
   | `VITE_API_BASE_URL` | Public origin of the backend, e.g. `https://api.example.com` |

   `VITE_*` values are inlined into the bundle at build time, so redeploy after
   changing them. Without this variable the app falls back to
   `http://127.0.0.1:8000` and every request fails in production.
3. Deploy. The output is `frontend/dist`.

## Backend: container host, not Vercel

The API cannot run on Vercel Functions:

- `POST /api/v1/sandbox/run` starts sibling Docker containers through the host
  socket. Serverless functions have no Docker daemon.
- Chat streams over SSE with calls that can exceed a function's duration limit.
- Uploads are written to a volume (`/data/uploads`); the function filesystem is
  ephemeral.
- Rate limiting is in-process, so it does not hold across invocations.
- Migrations run from the image entrypoint, not per request.

Any host that runs `docker-compose.yml` as-is works. A single small VM
(1 vCPU / 2 GB) is enough and is the only option that keeps sandbox execution,
because it needs the Docker socket:

```bash
git clone https://github.com/okub-crypto/codepilot-ai.git
cd codepilot-ai
cp .env.example .env      # then fill it in
docker compose -f docker-compose.yml -f docker-compose.sandbox.yml up -d --build
```

On a host without a Docker socket, start the stack without the sandbox override
and set `SANDBOX_ENABLED=false`.

### Backend environment variables

| Name | Notes |
| --- | --- |
| `SECRET_KEY` | ≥32 chars, unique per environment |
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host:5432/db` |
| `GROQ_API_KEY` | Provider key; never commit it |
| `CORS_ORIGINS` | Must include the Vercel origin, e.g. `https://codepilot.vercel.app` |
| `TRUSTED_HOSTS` | Backend hostname(s), comma-separated |
| `FRONTEND_URL` | Vercel origin, used in verification emails |
| `LLM_HISTORY_TOKEN_BUDGET` | See `.env.example`; size it to the provider quota |
| `ENV` | `production` enables strict configuration validation |

### Managed PostgreSQL

Point `DATABASE_URL` at a managed instance (Neon, Supabase, RDS) instead of the
compose service when the database must outlive the VM. Migrations run
automatically on container start.

## Health checks

- `GET /api/v1/healthz` — process liveness.
- `GET /api/v1/readyz` — database and LLM provider readiness; use it for the
  platform health check.

## Post-deploy checklist

1. `GET /api/v1/readyz` returns `{"status":"ready","llm_configured":true}`.
2. Register an account, verify the email if `REQUIRE_EMAIL_VERIFICATION=true`,
   then log in.
3. Send one chat message and confirm the reply streams back.
4. Open the backend's `/docs` for the API reference.
