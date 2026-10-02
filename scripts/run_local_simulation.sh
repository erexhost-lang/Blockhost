#!/usr/bin/env bash
# =============================================================================
# Blockhost 100% local end-to-end simulation (Ubuntu PC, pre-AWS).
#
# Starts the shared infrastructure as Docker containers:
#   - Postgres 16 on 127.0.0.1:5432   (matches src/.env DATABASE_URL)
#   - Redis 7    on 127.0.0.1:6379
#   - Caddy 2    on host network: 80 / 443 + Admin API on 127.0.0.1:2019
#     (the Control Plane injects per-app routes via the Admin API)
#
# Then applies Alembic migrations and writes deploy/local/.env.local with the
# exact environment for the 4 local terminals (Control Plane / Agent / Trivia /
# Caddy logs). Idempotent: existing containers are restarted, not recreated.
#
# Usage:   bash scripts/run_local_simulation.sh [--no-migrate]
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCAL_DIR="$REPO_ROOT/deploy/local"

PG_CONTAINER="blockhost-local-postgres"
REDIS_CONTAINER="blockhost-local-redis"
CADDY_CONTAINER="blockhost-local-caddy"

# --- Connection settings (must match src/.env so the backend can connect) ---
PG_USER="${PG_USER:-blockhost}"
PG_PASSWORD="${PG_PASSWORD:-7e60dad6e884cdb0}"
PG_DB="${PG_DB:-blockhost}"
PG_PORT="${PG_PORT:-5432}"
REDIS_PORT="${REDIS_PORT:-6379}"
APP_BASE_DOMAIN="${APP_BASE_DOMAIN:-lvh.me}"

# Shared agent/node token: reuse the one configured in src/.env when present.
AGENT_TOKEN="$(grep -E '^WORKER_AGENT_TOKEN=' "$REPO_ROOT/src/.env" 2>/dev/null | head -n1 | cut -d= -f2- || true)"
AGENT_TOKEN="${AGENT_TOKEN//\"/}"; AGENT_TOKEN="${AGENT_TOKEN//\'}"
AGENT_TOKEN="${AGENT_TOKEN:-change-me-in-dev}"

RUN_MIGRATIONS=1
[[ "${1:-}" == "--no-migrate" ]] && RUN_MIGRATIONS=0

log()  { printf '\033[1;32m[sim]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[sim]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[sim]\033[0m %s\n' "$*" >&2; exit 1; }

require_docker() {
  command -v docker >/dev/null 2>&1 || die "docker is not installed or not on PATH."
  docker info >/dev/null 2>&1 || die "Cannot reach the Docker daemon (try: sudo usermod -aG docker \$USER && newgrp docker)."
}

container_exists() { docker ps -a --format '{{.Names}}' | grep -qx "$1"; }
port_in_use()      { ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1$"; }

start_or_create() { # $1 name  $2 image  $3... docker run args
  local name="$1" image="$2"; shift 2
  if container_exists "$name"; then
    log "Restarting existing container $name"
    docker start "$name" >/dev/null
  else
    log "Creating $name ($image)"
    docker run -d --name "$name" "$@" "$image" >/dev/null
  fi
}

wait_for_postgres() {
  log "Waiting for Postgres to accept connections…"
  for _ in $(seq 1 60); do
    if docker exec "$PG_CONTAINER" pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
      log "Postgres is ready."
      return 0
    fi
    sleep 1
  done
  die "Postgres did not become healthy within 60s (docker logs $PG_CONTAINER)."
}

require_docker

# ---------------------------------------------------------------- Postgres --
if container_exists "$PG_CONTAINER"; then
  start_or_create "$PG_CONTAINER" "postgres:16-alpine" # args ignored on restart path
elif port_in_use "$PG_PORT"; then
  warn "Port $PG_PORT is busy and $PG_CONTAINER does not exist."
  warn "Assuming it is your existing Blockhost Postgres — reusing it instead of starting a new one."
else
  docker run -d --name "$PG_CONTAINER" \
    -e "POSTGRES_USER=$PG_USER" -e "POSTGRES_PASSWORD=$PG_PASSWORD" -e "POSTGRES_DB=$PG_DB" \
    -p "127.0.0.1:$PG_PORT:5432" \
    -v blockhost_local_pgdata:/var/lib/postgresql/data \
    --health-cmd "pg_isready -U $PG_USER -d $PG_DB" \
    --health-interval 5s --health-timeout 3s --health-retries 30 \
    postgres:16-alpine >/dev/null
  log "Postgres started on 127.0.0.1:$PG_PORT (user=$PG_USER db=$PG_DB)"
fi
if container_exists "$PG_CONTAINER"; then wait_for_postgres; fi

# ------------------------------------------------------------------- Redis --
if container_exists "$REDIS_CONTAINER"; then
  start_or_create "$REDIS_CONTAINER" "redis:7-alpine"
elif port_in_use "$REDIS_PORT"; then
  warn "Port $REDIS_PORT busy and $REDIS_CONTAINER does not exist — assuming your own Redis."
else
  docker run -d --name "$REDIS_CONTAINER" \
    -p "127.0.0.1:$REDIS_PORT:6379" \
    redis:7-alpine redis-server --save "" --appendonly no --maxmemory 64mb --maxmemory-policy allkeys-lru >/dev/null
  log "Redis started on 127.0.0.1:$REDIS_PORT"
fi

# ------------------------------------------------------------------- Caddy --
# --network host (Linux): Caddy can reach agent containers on 127.0.0.1:<host_port>
# and expose its Admin API on 127.0.0.1:2019 for dynamic route injection.
# If port 80 is taken by another service, fall back to 8080 automatically
# (PaaS app URLs then become http://<id>.lvh.me:8080).
CADDY_HTTP_PORT="${CADDY_HTTP_PORT:-80}"
if port_in_use "$CADDY_HTTP_PORT"; then
  warn "Port $CADDY_HTTP_PORT is already in use on the host — running Caddy on 8080 instead."
  warn "(Stop the conflicting service to use the standard port 80.)"
  CADDY_HTTP_PORT=8080
fi
RENDERED_CADDYFILE="$REPO_ROOT/tmp/Caddyfile.local.rendered"
mkdir -p "$(dirname "$RENDERED_CADDYFILE")"
sed "s/^:80 {/:$CADDY_HTTP_PORT {/" "$LOCAL_DIR/Caddyfile.local" > "$RENDERED_CADDYFILE"

# Recreate on every run so config/port changes take effect (state lives in named volumes).
docker rm -f "$CADDY_CONTAINER" >/dev/null 2>&1 || true
docker run -d --name "$CADDY_CONTAINER" \
  --network host \
  -v "$RENDERED_CADDYFILE:/etc/caddy/Caddyfile:ro" \
  -v blockhost_local_caddy_data:/data \
  -v blockhost_local_caddy_config:/config \
  caddy:2-alpine >/dev/null
log "Caddy started on host network (HTTP :$CADDY_HTTP_PORT, Admin API :2019)"

log "Waiting for the Caddy Admin API on 127.0.0.1:2019…"
CADDY_OK=0
for _ in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:2019/config/ >/dev/null 2>&1; then CADDY_OK=1; break; fi
  sleep 1
done
if [[ "$CADDY_OK" -eq 1 ]]; then
  log "Caddy Admin API is live (dynamic routing enabled)."
else
  warn "Caddy Admin API did not come up. Likely port 80/443/2019 is taken by another service."
  warn "Stop it (e.g. 'sudo systemctl stop caddy' or 'docker rm -f <caddy>') and rerun this script."
  warn "Container logs: docker logs $CADDY_CONTAINER"
fi

# -------------------------------------------------------------- Migrations --
if [[ "$RUN_MIGRATIONS" -eq 1 ]]; then
  export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://$PG_USER:$PG_PASSWORD@127.0.0.1:$PG_PORT/$PG_DB}"
  log "Applying Alembic migrations to $PG_DB…"
  if command -v uv >/dev/null 2>&1; then
    (cd "$REPO_ROOT" && uv run alembic upgrade head)
  else
    (cd "$REPO_ROOT" && alembic upgrade head)
  fi
fi

# ------------------------------------------------- Generated terminal env ---
ENV_FILE="$LOCAL_DIR/.env.local"
cat > "$ENV_FILE" <<EOF
# Generated by scripts/run_local_simulation.sh — do not commit (gitignored).
# Source this file in EVERY local terminal:  source "$ENV_FILE"

# --- Terminal 1: Control Plane ---
export DATABASE_URL="postgresql+psycopg://$PG_USER:$PG_PASSWORD@127.0.0.1:$PG_PORT/$PG_DB"
export REDIS_URL="redis://127.0.0.1:$REDIS_PORT/0"
export JWT_SECRET_KEY="local-dev-unified-jwt-secret"
export ALLOW_AUTO_NODE_REGISTRATION="true"
export CORS_ORIGINS="*"
export CADDY_ADMIN_URL="http://127.0.0.1:2019"
export PUBLIC_APP_BASE_DOMAIN="$APP_BASE_DOMAIN"
export PRODUCTION_MODE="false"
export REQUIRE_BILLING_FOR_APPS="true"
export REQUIRE_BILLING_FOR_DATABASES="true"

# --- Terminal 2: Agent Node ---
export AGENT_TOKEN="$AGENT_TOKEN"
export CONTROL_AGENT_TOKEN="$AGENT_TOKEN"
export NODE_NAME="local-node-1"
export NODE_PUBLIC_IP="127.0.0.1"
export CONTROLLER_WS_URL="ws://127.0.0.1:8000/api/nodes/ws"
export SERVERS_ROOT_DIR="$REPO_ROOT/agent_storage/local-node-1"
EOF
chmod 600 "$ENV_FILE"

# ------------------------------------------------------------------ Report --
log "Infrastructure is up. Written: $ENV_FILE"
cat <<EOF

=============================================================================
 LOCAL SIMULATION — 4 TERMINALS
=============================================================================

 Terminal 1 — Control Plane (FastAPI :8000):
   source "$ENV_FILE"
   cd "$REPO_ROOT" && uv run uvicorn blockhost_backend.main:app --host 127.0.0.1 --port 8000

 Terminal 2 — Agent Node (Docker executor :9000):
   source "$ENV_FILE"
   cd "$REPO_ROOT" && uv run uvicorn blockhost_agent.agent:app --host 127.0.0.1 --port 9000
   # Registers via ws://127.0.0.1:8000/api/nodes/ws with NODE_PUBLIC_IP=127.0.0.1

 Terminal 3 — Trivia Studio (FastAPI :8001):
   source "$ENV_FILE"
   cd ~/trivia/pylovable/backend && uv run uvicorn trivia.main:app --host 127.0.0.1 --port 8001

 Terminal 4 — Caddy Proxy (already running; follow its logs here):
   docker logs -f $CADDY_CONTAINER

=============================================================================
 BILLING SEED (once, after Terminal 1 is up):
   1. Edit user_email in:  deploy/local/seed_local_pro.sql
   2. docker exec -i $PG_CONTAINER psql -U $PG_USER -d $PG_DB < "$LOCAL_DIR/seed_local_pro.sql"

 SMOKE TESTS:
   Control plane:   curl http://127.0.0.1:8000/ping
   Caddy admin API: curl http://127.0.0.1:2019/config/
   Caddy HTTP:      curl -H 'Host: api.lvh.me' http://127.0.0.1:$CADDY_HTTP_PORT/ping
   PaaS app URL:    http://<deployment-id-prefix>.$APP_BASE_DOMAIN(:$CADDY_HTTP_PORT if on 8080)
=============================================================================
EOF
