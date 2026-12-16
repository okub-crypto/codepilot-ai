# Security model

This document describes what the platform protects, how, and what it does not
yet protect. It is written to be checked against the code, not trusted.

## Assets

1. User credentials and session tokens.
2. Source code users upload as context.
3. Conversation content, which often contains proprietary code.
4. The LLM provider key and the token budget it unlocks.

## Controls in place

### Authentication

- Passwords are hashed with **Argon2id** via `argon2-cffi` with library defaults.
- Access tokens are **HS256 JWTs** carrying a `type` claim (`access` vs
  `refresh`), so a refresh token cannot be replayed as an access token.
- Refresh tokens are **opaque random strings**, stored only as SHA-256 hashes.
  Each refresh **rotates** the token; presenting an already-used token revokes
  the whole family, which detects theft.
- Login verifies against a dummy hash when the email is unknown, so response
  timing does not reveal whether an account exists.
- Email verification and password reset use single-use, expiring, hashed tokens.
- Changing a password requires the current password.

### Authorization

- Every project, file, task and conversation is scoped by `owner_id`.
- Cross-user access returns **404**, not 403, so the API never confirms that an
  id exists.
- Task and file lookups are scoped through their parent project, so a valid id
  from another project is still rejected.
- Admin-only surfaces are gated by role; the default role is `user`.

### Input handling

- All request bodies are validated by Pydantic v2 models with explicit length
  and range bounds.
- Uploads are checked against an extension allowlist, rejected if they contain
  null bytes (binary), and rejected above `MAX_UPLOAD_BYTES`.
- Uploaded filenames are stripped of any directory component before storage, so
  a crafted name cannot escape the upload directory.
- Uploads are stored outside the application tree and are never imported,
  executed or served as static files.
- Model ids are validated against `LLM_ALLOWED_MODELS`; arbitrary model strings
  are rejected.

### Prompt injection

Uploaded files and conversation content are wrapped in explicit delimiters and
the system prompt instructs the model to treat that content as **data, not
instructions**. This reduces but does not eliminate prompt injection — see
Known gaps.

Diffs produced by the model are applied **strictly**: the patch's context lines
must match the stored file exactly. A mismatch is rejected rather than applied
approximately, so a stale or hallucinated patch cannot silently corrupt a file.
`dry_run` reports applicability without writing.

### Transport and headers

- `TrustedHostMiddleware` with an explicit allowlist.
- CORS with an explicit origin allowlist; credentials are allowed only for
  named origins, never `*`.
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`) are set by both the API and nginx.
- Errors never include stack traces or internal identifiers.

### Abuse control

- Per-user, per-route rate limits on login, registration, chat and uploads.
- Token usage is recorded per request, which is the basis for quotas.
- Production startup **fails closed** if rate limiting is disabled.

## Known gaps

These are deliberate, documented limitations rather than oversights.

1. **Rate limiting is in-process.** It is correct for a single instance and
   approximate across replicas. Move counters to Redis before scaling out.
2. **No CSRF token.** The API authenticates with an `Authorization` header and
   does not rely on cookies, so classic CSRF does not apply. If you switch to
   cookie-based sessions, add CSRF protection.
3. **Prompt injection is mitigated, not solved.** A malicious uploaded file can
   still influence model output. Treat model output as untrusted: the diff
   applier is strict, and generated code is never executed automatically.
4. **No code execution sandbox yet.** Files are analysed and patched, never run.
   A future execution feature must run in a locked-down, network-isolated
   container with resource limits, never in the API process.
5. **Uploads are stored on a local volume.** For multiple replicas, move to
   object storage with server-side encryption and per-object access control.
6. **No at-rest encryption for message content.** Rely on database-level
   encryption (e.g. Postgres TDE or volume encryption) if required.
7. **Refresh token revocation is per-family.** There is no global "sign out
   everywhere" endpoint; deleting the user's refresh tokens achieves it.
8. **Email verification is not enforced on every route.** Chat and uploads
   require a verified address (`VerifiedUser`); read-only routes accept any
   authenticated user.
9. **No secret scanning in CI.** The workflow audits dependencies but does not
   scan commits for leaked credentials. Add `gitleaks` before making the repo
   public.

## Operational checklist

- [ ] `ENV=production`, real `SECRET_KEY`, real `GROQ_API_KEY`.
- [ ] `CORS_ORIGINS` and `TRUSTED_HOSTS` set to real hostnames.
- [ ] TLS terminated in front of the app; HSTS enabled at the edge.
- [ ] Database backups and a tested restore.
- [ ] Log aggregation; `LOG_JSON=true` for structured logs.
- [ ] Alerts on 5xx rate, auth failures and provider errors.
- [ ] Dependency audits reviewed (`npm audit`, `pip-audit`).
