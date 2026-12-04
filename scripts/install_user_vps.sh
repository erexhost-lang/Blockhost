#!/usr/bin/env bash
# =============================================================================
# BlockHost — Dedicated VPS Node Bootstrap & Protection Script
#
# Installs Docker, Caddy, configures /etc/motd SSH banner,
# and installs blockhost-agent.service with OOMScoreAdjust=-900
# to protect the BlockHost agent from user SSH/OOM activity.
#
# Usage:
#   sudo bash scripts/install_user_vps.sh --token <bh_node_token> --control-plane-url <url>
# =============================================================================
set -euo pipefail

TOKEN=""
CONTROL_PLANE_URL=""
CUSTOMER_SSH_PUBLIC_KEY_FILE=""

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
        --customer-ssh-public-key-file)
            CUSTOMER_SSH_PUBLIC_KEY_FILE="$2"
            shift 2
            ;;
        --customer-ssh-public-key-file=*)
            CUSTOMER_SSH_PUBLIC_KEY_FILE="${1#*=}"
            shift 1
            ;;
        *)
            echo "Unknown argument: $1"
            exit 1
            ;;
    esac
done

if [ -z "$TOKEN" ]; then
    echo "⚠️ Warning: No --token provided. You can set it later in /etc/blockhost/agent.env"
fi

if [ -z "$CONTROL_PLANE_URL" ]; then
    CONTROL_PLANE_URL="https://api.blockhost.io"
fi

echo "================================================================="

echo " BlockHost Dedicated VPS Setup"
echo " Control Plane URL: ${CONTROL_PLANE_URL}"
echo "================================================================="

# --- 1. System packages ---
echo "[1/5] Installing prerequisite system packages..."
apt-get update -qq
apt-get install -y --no-install-recommends \
    curl \
    git \
    ca-certificates \
    gnupg \
    lsb-release \
    python3 \
    python3-pip \
    python3-venv \
    libcap2-bin \
    net-tools

# --- 2. Install Docker ---
echo "[2/5] Ensuring Docker is installed..."
if ! command -v docker &> /dev/null; then
    echo "Installing Docker via official get.docker.com script..."
    curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
    sh /tmp/get-docker.sh
    rm -f /tmp/get-docker.sh
fi
systemctl enable docker
systemctl start docker

# --- 3. Install Caddy ---
echo "[3/5] Ensuring Caddy is installed..."
if ! command -v caddy &> /dev/null; then
    echo "Installing Caddy web server..."
    apt-get install -y debian-keyring debian-archive-keyring apt-transport-https
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg --yes
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq
    apt-get install -y caddy
fi
systemctl enable caddy
systemctl start caddy

# --- 4. Setup /etc/motd banner ---
echo "[4/5] Configuring SSH /etc/motd banner..."
MOTD_BANNER='
================================================================================
⚠️  WARNING: MANAGED BLOCKHOST DEDICATED VPS
Please DO NOT stop, kill, or modify "blockhost-agent" or "caddy" services.
Stopping or modifying these core services will break your deployments,
automated SSL certificates, domain routing, and platform telemetry!
================================================================================
'
echo "$MOTD_BANNER" > /etc/motd

# Also inject into dynamic motd if present
if [ -d /etc/update-motd.d ]; then
    cat <<'EOF' > /etc/update-motd.d/99-blockhost-banner
#!/usr/bin/env bash
cat <<'BANNER'
================================================================================
⚠️  WARNING: MANAGED BLOCKHOST DEDICATED VPS
Please DO NOT stop, kill, or modify "blockhost-agent" or "caddy" services.
Stopping or modifying these core services will break your deployments,
automated SSL certificates, domain routing, and platform telemetry!
================================================================================
BANNER
EOF
    chmod +x /etc/update-motd.d/99-blockhost-banner
fi

# --- 4b. Install customer SSH access and disable password login ---
echo "[4/5] Installing the customer's SSH key and disabling password login..."
if [ -n "$CUSTOMER_SSH_PUBLIC_KEY_FILE" ] && [ -s "$CUSTOMER_SSH_PUBLIC_KEY_FILE" ]; then
    install -d -m 700 /root/.ssh
    touch /root/.ssh/authorized_keys
    chmod 600 /root/.ssh/authorized_keys
    if ! grep -Fqx "$(cat "$CUSTOMER_SSH_PUBLIC_KEY_FILE")" /root/.ssh/authorized_keys; then
        cat "$CUSTOMER_SSH_PUBLIC_KEY_FILE" >> /root/.ssh/authorized_keys
    fi
    cat > /etc/ssh/sshd_config.d/90-blockhost-key-only.conf <<'SSH'
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PubkeyAuthentication yes
SSH
    sshd -t
    systemctl restart ssh || systemctl restart sshd
    rm -f "$CUSTOMER_SSH_PUBLIC_KEY_FILE"
else
    echo "No customer key supplied; leaving SSH authentication policy unchanged for this non-customer node."
fi

# --- 5. Configure BlockHost Agent environment & systemd service ---
echo "[5/5] Configuring /etc/blockhost/agent.env and systemd service..."
mkdir -p /etc/blockhost
chmod 700 /etc/blockhost

cat <<EOF > /etc/blockhost/agent.env
TOKEN=${TOKEN}
CONTROL_PLANE_URL=${CONTROL_PLANE_URL}
AGENT_PORT=9000
NODE_PUBLIC_IP=$(curl -s https://api.ipify.org || echo "")
AGENT_BIND_IP=${AGENT_BIND_IP:-127.0.0.1}
EOF
chmod 600 /etc/blockhost/agent.env

# Write blockhost-agent systemd service with OOMScoreAdjust=-900
cat <<'EOF' > /etc/systemd/system/blockhost-agent.service
[Unit]
Description=BlockHost Node Agent
Documentation=https://github.com/seems/blockhost
After=network-online.target docker.service caddy.service
Wants=network-online.target docker.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/blockhost
EnvironmentFile=-/etc/blockhost/agent.env

ExecStart=/bin/sh -c 'exec /opt/blockhost/.venv/bin/python3 -m uvicorn blockhost_agent.agent:app --host "$${AGENT_BIND_IP:-0.0.0.0}" --port 9000 --workers 1'

# Reliability & OOM Protection:
# OOMScoreAdjust=-900 ensures user SSH activity / greedy user containers
# will never trigger Linux kernel OOM killing the BlockHost agent.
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

# Ensure /opt/blockhost and virtualenv exist
mkdir -p /opt/blockhost
if [ ! -d "/opt/blockhost/.venv" ]; then
    echo "Creating python venv in /opt/blockhost/.venv..."
    python3 -m venv /opt/blockhost/.venv
    /opt/blockhost/.venv/bin/pip install --upgrade pip --quiet || true
    /opt/blockhost/.venv/bin/pip install fastapi uvicorn psutil httpx "python-jose[cryptography]" zstandard --quiet || true
fi

systemctl daemon-reload
systemctl enable blockhost-agent
systemctl restart blockhost-agent || true

echo "================================================================="
echo " ✅ BlockHost Dedicated VPS Setup Complete!"
echo " Service installed with Restart=always and OOMScoreAdjust=-900"
echo " Configuration: /etc/blockhost/agent.env"
echo "================================================================="
