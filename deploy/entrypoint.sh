#!/bin/sh
set -e
cd /app
# Migrations run exactly once per stack up: only the dedicated `migrate`
# compose service sets RUN_MIGRATIONS=1. api/worker start after it succeeds.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    alembic upgrade head
fi
cd /app/src
exec "$@"
