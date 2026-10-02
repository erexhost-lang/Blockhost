#!/usr/bin/env bash
# =============================================================================
# Start the full local dev stack for testing:
#   infra containers -> control plane :8000, agent :9000, Trivia studio :8001
# Idempotent: safe to run when things are already up (it skips live services).
# Logs: /tmp/blockhost-controlplane.log /tmp/blockhost-agent.log /tmp/trivia.log
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TRIVIA_ROOT="$HOME/trivia/pylovable"

port_up() { curl -sf -m 2 "http://127.0.0.1:$1$2" >/dev/null 2>&1; }

# --- 1. Infrastructure containers -------------------------------------------
for c in blockhost-local-postgres blockhost-local-redis blockhost-local-caddy; do
  state=$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || echo "missing")
  if [ "$state" != "true" ]; then
    echo "[stack] starting $c"
    docker start "$c" >/dev/null
  fi
done

# --- 2. Service processes -----------------------------------------------------
source "$REPO_ROOT/deploy/local/.env.local"

cd "$REPO_ROOT"
if ! port_up 8000 /ping; then
  echo "[stack] starting control plane :8000"
  nohup .venv/bin/python -m uvicorn blockhost_backend.main:app --host 127.0.0.1 --port 8000 \
    > /tmp/blockhost-controlplane.log 2>&1 &
fi
if ! port_up 9000 /agent/health; then
  echo "[stack] starting agent :9000"
  NODE_PUBLIC_IP=127.0.0.1 nohup .venv/bin/python -m uvicorn blockhost_agent.agent:app \
    --host 127.0.0.1 --port 9000 > /tmp/blockhost-agent.log 2>&1 &
fi
if ! port_up 8001 /; then
  echo "[stack] starting Trivia studio :8001"
  (
    cd "$TRIVIA_ROOT/backend"
    # Trivia keeps its own SQLite DB — the Blockhost .env.local exports a
    # Postgres DATABASE_URL that must not leak into this process.
    unset DATABASE_URL REDIS_URL
    export DATABASE_URL="sqlite+aiosqlite:///./trivia.db"
    JWT_SECRET_KEY="${JWT_SECRET_KEY:-local-dev-unified-jwt-secret}" \
    BLOCKHOST_API_URL="http://127.0.0.1:8000" \
    BLOCKHOST_BASE_DOMAIN="${PUBLIC_APP_BASE_DOMAIN:-lvh.me}" \
    nohup ../venv/bin/python -m uvicorn trivia.main:app --host 127.0.0.1 --port 8001 \
      > /tmp/trivia.log 2>&1 &
  )
fi

# --- 3. Health wait -----------------------------------------------------------
for _ in $(seq 1 30); do
  if port_up 8000 /ping && port_up 9000 /agent/health && port_up 8001 /; then
    echo "[stack] all services healthy:"
    echo "  Control plane  http://127.0.0.1:8000  (/ping, /docs)"
    echo "  Agent          http://127.0.0.1:9000"
    echo "  Trivia studio  http://127.0.0.1:8001"
    exit 0
  fi
  sleep 1
done

echo "[stack] ERROR: a service did not become healthy in 30s. Check:"
echo "  tail /tmp/blockhost-controlplane.log /tmp/blockhost-agent.log /tmp/trivia.log"
exit 1
