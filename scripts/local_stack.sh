#!/usr/bin/env bash
# Bring the local Blockhost stack up (or down / check status).
#   blockhost-up          start everything (idempotent)
#   blockhost-up stop     stop everything
#   blockhost-up status   show what's running
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLOCKHOST_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
STUDIO_DIR="${HOME}/trivia/pylovable"
VPS_DIR="${HOME}/blockhost-vps"
LOGDIR="/tmp"

bh_port_up() { curl -s -m 2 -o /dev/null "http://127.0.0.1:$1" ; }

start_service() {
    # $1 name  $2 port  $3 logfile  $4... command
    local name="$1" port="$2" log="$3"; shift 3
    if bh_port_up "$port"; then
        echo "  ✓ $name already running on :$port"
        return 0
    fi
    nohup setsid "$@" > "$log" 2>&1 </dev/null &
    disown
    echo "  ▶ started $name on :$port (log: $log)"
}

wait_port() {
    local port="$1" name="$2" tries="${3:-30}"
    for _ in $(seq 1 "$tries"); do
        if bh_port_up "$port"; then echo "  ✓ $name is up on :$port"; return 0; fi
        sleep 1
    done
    echo "  ✗ $name did not come up on :$port — check its log"
    return 1
}

do_stop() {
    echo "Stopping local stack…"
    pkill -f "[u]vicorn blockhost_backend.main:app" 2>/dev/null && echo "  ■ Blockhost API"
    pkill -f "[u]vicorn blockhost_agent"          2>/dev/null && echo "  ■ Blockhost agent"
    pkill -f "[u]vicorn backend.trivia.main:app"  2>/dev/null && echo "  ■ Studio backend"
    pkill -f "[u]vicorn vps_control.main:app"      2>/dev/null && echo "  ■ VPS control"
    pkill -f "[n]ext dev"                          2>/dev/null && echo "  ■ Studio frontend / Website"
    docker stop blockhost-local-postgres blockhost-local-redis 2>/dev/null >/dev/null && echo "  ■ postgres/redis"
}

do_status() {
    for svc in "Blockhost API:8080" "Blockhost agent:9000" "Studio backend:8000" "VPS control:8200"; do
        name="${svc%%:*}"; port="${svc##*:}"
        bh_port_up "$port" && echo "  ✓ $name :$port" || echo "  ✗ $name :$port"
    done
    bh_port_up 3000 && echo "  ✓ Studio frontend :3000" || echo "  ✗ Studio frontend :3000"
    bh_port_up 3001 && echo "  ✓ Blockhost Website :3001" || echo "  ✗ Blockhost Website :3001"
    docker ps --format '{{.Names}}' 2>/dev/null | grep -q blockhost-local-postgres \
        && echo "  ✓ postgres/redis containers" || echo "  ✗ postgres/redis containers"
}

case "${1:-start}" in
  stop)  do_stop ;;
  status) do_status ;;
  start|"")
    echo "Starting local Blockhost stack…"

    if ! docker ps --format '{{.Names}}' 2>/dev/null | grep -q blockhost-local-postgres; then
        docker start blockhost-local-postgres blockhost-local-redis >/dev/null 2>&1 \
            && echo "  ▶ started postgres/redis containers" \
            || echo "  ⚠ could not start containers (is docker running?)"
        sleep 4
    else
        echo "  ✓ postgres/redis already up"
    fi

    start_service "Blockhost API" 8080 "$LOGDIR/bh_api.log" \
        env -C "$BLOCKHOST_DIR" PYTHONPATH="$BLOCKHOST_DIR/src" "$BLOCKHOST_DIR/.venv/bin/uvicorn" \
        blockhost_backend.main:app --host 127.0.0.1 --port 8080

    start_service "Blockhost agent" 9000 "$LOGDIR/bh_agent.log" \
        env -C "$BLOCKHOST_DIR" PYTHONPATH="$BLOCKHOST_DIR/src" \
        AGENT_TOKEN="8c2f634c0376a44b487ef856e47e3f42" \
        CONTROL_AGENT_TOKEN="8c2f634c0376a44b487ef856e47e3f42" \
        NODE_NAME="local-node-1" \
        NODE_PUBLIC_IP="127.0.0.1" \
        CONTROLLER_WS_URL="ws://127.0.0.1:8080/api/nodes/ws" \
        SERVERS_ROOT_DIR="$BLOCKHOST_DIR/agent_storage/local-node-1" \
        "$BLOCKHOST_DIR/.venv/bin/uvicorn" \
        blockhost_agent.agent:app --host 127.0.0.1 --port 9000

    start_service "Studio backend" 8000 "$LOGDIR/studio_api.log" \
        env -C "$STUDIO_DIR" "$STUDIO_DIR/venv/bin/uvicorn" backend.trivia.main:app \
        --host 127.0.0.1 --port 8000

    if [ -d "$VPS_DIR" ]; then
        start_service "VPS control" 8200 "$LOGDIR/vps_api.log" \
            env -C "$VPS_DIR" "$VPS_DIR/.venv/bin/uvicorn" \
            vps_control.main:app --host 127.0.0.1 --port 8200
    fi

    start_service "Studio frontend" 3000 "$LOGDIR/studio_frontend.log" \
        env -C "$STUDIO_DIR/frontend" npm run dev

    start_service "Blockhost Website" 3001 "$LOGDIR/bh_website.log" \
        env -C "$BLOCKHOST_DIR/website" npm run dev

    if ! bh_port_up 8080; then wait_port 8080 "Blockhost API" 10; fi
    if ! bh_port_up 9000; then wait_port 9000 "Blockhost agent" 10; fi
    if ! bh_port_up 8000; then wait_port 8000 "Studio backend" 10; fi
    if [ -d "$VPS_DIR" ] && ! bh_port_up 8200; then wait_port 8200 "VPS control" 10; fi
    if ! bh_port_up 3001; then wait_port 3001 "Blockhost Website" 15; fi
    if ! bh_port_up 3000; then wait_port 3000 "Studio frontend" 15; fi

    echo
    do_status
    echo
    echo "Test account: dev@laptop.dev / devpass123  (bh whoami to check)"
    ;;
  *) echo "usage: blockhost-up [start|stop|status]" ;;
esac
