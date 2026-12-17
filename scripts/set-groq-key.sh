#!/usr/bin/env bash
# Wire GROQ_API_KEY into the CodePilot AI backend without ever exposing it.
#
#   ./scripts/set-groq-key.sh < /path/to/key.txt     # or: pbpaste | ./scripts/set-groq-key.sh
#   DRY_RUN=1 ./scripts/set-groq-key.sh < /path/to/key.txt
#
# The key is read from stdin, so it never appears in argv (`ps`), shell history
# or this script's output. It is written to .env (mode 0600, git-ignored), then
# only the backend container is recreated.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

KEY="$(cat)"
KEY="${KEY//[$'\r\n\t ']/}"

if [[ -z "$KEY" ]]; then
  echo "error: no key on stdin" >&2
  exit 2
fi
if [[ "$KEY" != gsk_* ]]; then
  echo "error: not a Groq key (expected the gsk_ prefix); got ${#KEY} chars" >&2
  exit 2
fi

umask 077
TARGET=".env"
if [[ "${DRY_RUN:-0}" == "1" ]]; then
  TARGET="$(mktemp)"
fi
[[ -f "$TARGET" ]] || : > "$TARGET"

KEY="$KEY" TARGET="$TARGET" python3 - <<'PY'
import os, pathlib
key = os.environ.pop("KEY")
path = pathlib.Path(os.environ["TARGET"])
lines = path.read_text().splitlines() if path.exists() else []
out, seen = [], False
for line in lines:
    if line.startswith("GROQ_API_KEY="):
        out.append(f"GROQ_API_KEY={key}")
        seen = True
    else:
        out.append(line)
if not seen:
    out.append(f"GROQ_API_KEY={key}")
path.write_text("\n".join(out) + "\n")
PY

chmod 600 "$TARGET"
echo "wrote GROQ_API_KEY to $TARGET (${#KEY} chars, mode 600)"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
  echo "dry run: backend not restarted"
  exit 0
fi

# Use sudo only when the daemon is not reachable as the current user.
DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
  DOCKER=(sudo docker)
fi

COMPOSE=("${DOCKER[@]}" compose -f docker-compose.yml)
if [[ -f docker-compose.sandbox.yml ]]; then
  COMPOSE+=(-f docker-compose.sandbox.yml)
fi
"${COMPOSE[@]}" up -d backend >/dev/null

echo -n "waiting for llm_configured: true "
for _ in $(seq 1 40); do
  if curl -fsS --max-time 5 http://127.0.0.1:8000/readyz 2>/dev/null | grep -q '"llm_configured":true'; then
    echo "- ok"
    exit 0
  fi
  echo -n "."
  sleep 2
done
echo
echo "error: /readyz still reports llm_configured:false; see: docker compose logs backend | tail -40" >&2
exit 1
