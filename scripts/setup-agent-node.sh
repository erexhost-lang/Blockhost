#!/usr/bin/env bash
# ==============================================================================
# BlockHost — Worker Node Agent Setup & Registration Script
#
# Supports both:
# 1. Container Mode (--container / --docker):
#    Spins up a lightweight agent container with Docker socket access.
# 2. Dedicated VPS Mode (default on bare metal):
#    Configures Docker, Caddy, OOM protection (-900), and systemd service.
#
# Usage:
#   # Container mode (clean-room / single-host testing):
#   ./scripts/setup-agent-node.sh --token <bh_node_token> --control-plane-url <url> --container
#
#   # Bare-metal / VPS mode:
#   sudo ./scripts/setup-agent-node.sh --token <bh_node_token> --control-plane-url <url>
# ==============================================================================
set -euo pipefail

TOKEN=""
CONTROL_PLANE_URL="http://localhost:8000"
NODE_NAME="node-worker-1"
AGENT_PORT=9000
AGENT_BIND_IP="127.0.0.1"
OVERRIDE_NETWORK=""
MODE="auto" # "auto", "container", or "vps"
IMAGE_NAME="blockhost-pro:latest"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --token|-t)
            TOKEN="$2"
            shift 2
            ;;
        --token=*)
            TOKEN="${1#*=}"
            shift 1
            ;;
        --control-plane-url|-c)
            CONTROL_PLANE_URL="$2"
            shift 2
            ;;
        --control-plane-url=*)
            CONTROL_PLANE_URL="${1#*=}"
            shift 1
            ;;
        --node-name|-n)
            NODE_NAME="$2"
            shift 2
            ;;
        --node-name=*)
            NODE_NAME="${1#*=}"
            shift 1
            ;;
        --port|-p)
            AGENT_PORT="$2"
            shift 2
            ;;
        --agent-bind-ip)
            AGENT_BIND_IP="$2"
            shift 2
            ;;
        --network)
            OVERRIDE_NETWORK="$2"
            shift 2
            ;;
        --container|--docker)
            MODE="container"
            shift 1
            ;;
        --vps|--systemd)
            MODE="vps"
            shift 1
            ;;
        *)
            echo "Unknown argument: $1"
            shift 1
            ;;
    esac
done

if [ -z "$TOKEN" ]; then
    echo "❌ Error: Node provisioning token is required (--token <bh_node_...>)!"
    echo "Generate one via: POST /api/v1/nodes/provision-token"
    exit 1
fi

echo "================================================================="
echo " 🚀 BlockHost Worker Node Setup"
echo " Node Name         : ${NODE_NAME}"
echo " Control Plane URL : ${CONTROL_PLANE_URL}"
echo " Agent Port        : ${AGENT_PORT}"
echo " Mode              : ${MODE}"
echo "================================================================="

# Auto-detect mode if not explicitly forced
if [ "$MODE" = "auto" ]; then
    if ! command -v systemctl &> /dev/null || [ -f /.dockerenv ] || [ -f /run/.containerenv ]; then
        MODE="container"
    else
        MODE="vps"
    fi
fi

# ------------------------------------------------------------------------------
# CONTAINER MODE
# ------------------------------------------------------------------------------
if [ "$MODE" = "container" ]; then
    echo "[1/2] Preparing Docker agent container..."

    if ! command -v docker &> /dev/null; then
        echo "❌ Error: Docker is required for container mode."
        exit 1
    fi

    # Stop any existing agent container with this name
    docker rm -f "${NODE_NAME}" 2>/dev/null || true

    STORAGE_DIR="$(pwd)/agent_storage/${NODE_NAME}"
    mkdir -p "${STORAGE_DIR}/servers" "${STORAGE_DIR}/deployments" "${STORAGE_DIR}/versions"

    # Identify network: join compose network if available, else host
    NET_ARGS="--network host"
    COMPOSE_NET="${OVERRIDE_NETWORK}"

    if [ -z "$COMPOSE_NET" ]; then
        # Check network of running api container
        API_CONTAINER=$(docker ps --filter "name=api" --format "{{.Names}}" | grep -E "(^|_)api(-|_|1|$)" | head -n 1 || true)
        if [ -n "$API_CONTAINER" ]; then
            DETECTED_NET=$(docker inspect "$API_CONTAINER" --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' 2>/dev/null || true)
            if [ -n "$DETECTED_NET" ]; then
                COMPOSE_NET="$DETECTED_NET"
            fi
        fi
    fi

    if [ -z "$COMPOSE_NET" ] && [ -n "${COMPOSE_PROJECT_NAME:-}" ]; then
        COMPOSE_NET=$(docker network ls --format "{{.Name}}" | grep -E "^${COMPOSE_PROJECT_NAME}.*pro-net" | head -n 1 || true)
    fi

    if [ -z "$COMPOSE_NET" ]; then
        COMPOSE_NET=$(docker network ls --format "{{.Name}}" | grep -E "blockhost.*pro-net|pro-net$" | head -n 1 || true)
    fi

    if [ -n "$COMPOSE_NET" ]; then
        NET_ARGS="--network ${COMPOSE_NET}"
    fi

    NODE_IP_PARAM="${NODE_NAME}"
    if [ -z "$COMPOSE_NET" ]; then
        NODE_IP_PARAM="127.0.0.1"
    fi

    echo "[2/2] Launching agent container '${NODE_NAME}' on port ${AGENT_PORT}..."
    docker run -d \
        --name "${NODE_NAME}" \
        --restart unless-stopped \
        ${NET_ARGS} \
        -p "${AGENT_BIND_IP}:${AGENT_PORT}:${AGENT_PORT}" \
        -v /var/run/docker.sock:/var/run/docker.sock \
        -v "${STORAGE_DIR}:/app/agent_storage" \
        -e TOKEN="${TOKEN}" \
        -e BH_NODE_TOKEN="${TOKEN}" \
        -e REGISTRATION_TOKEN="${TOKEN}" \
        -e CONTROL_PLANE_URL="${CONTROL_PLANE_URL}" \
        -e CONTROLLER_URL="${CONTROL_PLANE_URL}" \
        -e CONTROLLER_WS_URL="${CONTROL_PLANE_URL}/api/nodes/ws" \
        -e NODE_NAME="${NODE_NAME}" \
        -e AGENT_PORT="${AGENT_PORT}" \
        -e AGENT_BIND_IP="${AGENT_BIND_IP}" \
        -e NODE_PUBLIC_IP="${NODE_IP_PARAM}" \
        "${IMAGE_NAME}" \
        uvicorn blockhost_agent.agent:app --host 0.0.0.0 --port "${AGENT_PORT}"

    echo "✅ Agent container '${NODE_NAME}' is running!"
    echo "Checking registration logs..."
    sleep 3
    docker logs "${NODE_NAME}" | tail -n 10
    exit 0
fi

# ------------------------------------------------------------------------------
# DEDICATED VPS / SYSTEMD MODE
# ------------------------------------------------------------------------------
echo "[1/4] Installing prerequisite system packages..."
apt-get update -qq
apt-get install -y --no-install-recommends \
    curl git ca-certificates gnupg lsb-release python3 python3-pip python3-venv libcap2-bin net-tools

echo "[2/4] Ensuring Docker is installed..."
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sh
fi
systemctl enable docker
systemctl start docker

echo "[3/4] Ensuring Caddy is installed..."
if ! command -v caddy &> /dev/null; then
    apt-get install -y debian-keyring debian-archive-keyring apt-transport-https
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg --yes
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq
    apt-get install -y caddy
fi
systemctl enable caddy
systemctl start caddy

echo "[4/4] Configuring BlockHost Agent environment and systemd service..."
mkdir -p /etc/blockhost
chmod 700 /etc/blockhost

cat <<EOF > /etc/blockhost/agent.env
TOKEN=${TOKEN}
BH_NODE_TOKEN=${TOKEN}
REGISTRATION_TOKEN=${TOKEN}
CONTROL_PLANE_URL=${CONTROL_PLANE_URL}
NODE_NAME=${NODE_NAME}
AGENT_PORT=${AGENT_PORT}
AGENT_BIND_IP=${AGENT_BIND_IP}
PRODUCTION_MODE=true
NODE_PUBLIC_IP=$(curl -s https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')
EOF
chmod 600 /etc/blockhost/agent.env

cat <<'EOF' > /etc/systemd/system/blockhost-agent.service
[Unit]
Description=BlockHost Node Agent
After=network-online.target docker.service caddy.service
Wants=network-online.target docker.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/blockhost
EnvironmentFile=-/etc/blockhost/agent.env

ExecStart=/bin/sh -c 'exec /opt/blockhost/.venv/bin/python3 -m uvicorn blockhost_agent.agent:app --host "$${AGENT_BIND_IP}" --port ${AGENT_PORT} --workers 1'

Restart=always
RestartSec=5
StartLimitIntervalSec=60
StartLimitBurst=5
OOMScoreAdjust=-900

StandardOutput=journal
StandardError=journal
SyslogIdentifier=blockhost-agent

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable blockhost-agent
systemctl restart blockhost-agent || true

echo "================================================================="
echo " ✅ BlockHost Worker Node Setup Complete!"
echo " Service : systemctl status blockhost-agent"
echo " Config  : /etc/blockhost/agent.env"
echo "================================================================="
