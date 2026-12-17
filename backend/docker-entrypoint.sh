#!/bin/sh
# Apply migrations before serving so a fresh database is always in schema.
# SKIP_MIGRATIONS=1 lets a separate migration job own this step instead.
set -e

if [ "${SKIP_MIGRATIONS:-0}" != "1" ]; then
    echo "Applying database migrations..."
    alembic upgrade head
fi

exec "$@"
