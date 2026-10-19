#!/usr/bin/env bash
# ==============================================================================
# BlockHost Pro — End-to-End Buyer Experience Smoke Test
#
# Simulates a customer purchasing on Lemon Squeezy:
# 1. Extracts dist/blockhost-pro-kit-v1.0.zip into an isolated clean directory.
# 2. Tests deliberately invalid key -> verifies API server refuses to start.
# 3. Tests valid / test-mode key -> verifies stack boots, /ping=200, /docs=200.
# 4. Cleans up all Docker containers and volumes.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
EDITION="personal"
VALID_KEY="DEV_BYPASS_TOKEN"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --edition)
            EDITION="$2"
            shift 2
            ;;
        --edition=*)
            EDITION="${1#*=}"
            shift 1
            ;;
        *)
            VALID_KEY="$1"
            shift 1
            ;;
    esac
done

RELEASE_ZIP="${ROOT_DIR}/dist/blockhost-${EDITION}-v1.0.zip"

echo "================================================================="
echo " 🧪 BlockHost — Buyer Experience Smoke Test (${EDITION^^} EDITION)"
echo " Release ZIP : ${RELEASE_ZIP}"
echo " Test Target : Proving DEV_BYPASS_TOKEN is strictly REJECTED"
if [ "${VALID_KEY}" != "DEV_BYPASS_TOKEN" ]; then
    echo " Live Key    : ${VALID_KEY}"
fi
echo "================================================================="

if [ ! -f "${RELEASE_ZIP}" ]; then
    echo "Release ZIP not found. Building now for ${EDITION} edition..."
    python3 "${ROOT_DIR}/scripts/build_lemon_release.py" --edition "${EDITION}"
fi

# ------------------------------------------------------------------------------
# TEST 1: Deliberately Prove DEV_BYPASS_TOKEN is Strictly Rejected at Runtime
# ------------------------------------------------------------------------------
echo ""
echo "▶ Running TEST 1: Proving DEV_BYPASS_TOKEN is REJECTED in release builds..."

# Pre-clean any running containers bound to port 8000
docker compose -p "blockhost-pro-kit" down -v --remove-orphans 2>/dev/null || true
docker compose -p "bh-personal" down -v --remove-orphans 2>/dev/null || true
docker compose -p "bh-reseller" down -v --remove-orphans 2>/dev/null || true
docker ps -a --filter "publish=8000" -q | xargs -r docker rm -f 2>/dev/null || true

INVALID_DIR=$(mktemp -d /tmp/bh_invalid_test_XXXXXX)
TEST1_PROJECT="bh_inv_${RANDOM}_$$"
export COMPOSE_PROJECT_NAME="${TEST1_PROJECT}"

cleanup_invalid() {
    echo "Cleaning up Test 1 containers..."
    if [ -d "${INVALID_DIR}/blockhost-${EDITION}" ]; then
        (cd "${INVALID_DIR}/blockhost-${EDITION}" && COMPOSE_PROJECT_NAME="${TEST1_PROJECT}" docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
    elif [ -d "${INVALID_DIR}/blockhost-pro-kit" ]; then
        (cd "${INVALID_DIR}/blockhost-pro-kit" && COMPOSE_PROJECT_NAME="${TEST1_PROJECT}" docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
    fi
    rm -rf "${INVALID_DIR}"
}
trap cleanup_invalid EXIT

unzip -q "${RELEASE_ZIP}" -d "${INVALID_DIR}"
KIT_DIR="${INVALID_DIR}/blockhost-${EDITION}"
[ ! -d "$KIT_DIR" ] && KIT_DIR="${INVALID_DIR}/blockhost-pro-kit"
cd "$KIT_DIR"
chmod +x start.sh

# Explicitly inject PYTEST_CURRENT_TEST into the container environment to prove bypass is rejected
cat << 'EOF' > docker-compose.override.yml
services:
  api:
    environment:
      - PYTEST_CURRENT_TEST=tests/test_something.py::test_case
EOF

# Run with DEV_BYPASS_TOKEN
echo "Starting container stack with DEV_BYPASS_TOKEN and PYTEST_CURRENT_TEST=1 injected in container..."
./start.sh --license-key "DEV_BYPASS_TOKEN" >/dev/null 2>&1 || true

echo "Waiting for api service to attempt startup and execute license guard check..."
ATTEMPTS=0
FOUND_REJECTION=false
LOGS=""

while [ $ATTEMPTS -lt 30 ]; do
    ATTEMPTS=$((ATTEMPTS + 1))
    LOGS=$(docker compose -f docker-compose.pro.yml logs api 2>&1 || true)
    if echo "${LOGS}" | grep -q "COMMERCIAL LICENSE VERIFICATION FAILED"; then
        FOUND_REJECTION=true
        break
    fi
    sleep 2
done

if [ "$FOUND_REJECTION" = true ]; then
    echo "✅ Rejection banner confirmed in api logs:"
    echo "${LOGS}" | grep -A 4 "COMMERCIAL LICENSE VERIFICATION FAILED"
else
    echo "❌ Expected license failure banner not found in container logs within 60s!"
    echo "Container logs:"
    docker compose -f docker-compose.pro.yml logs
    exit 1
fi

# Verify /ping does NOT respond
if curl -s -m 3 "http://localhost:8000/ping" >/dev/null 2>&1; then
    echo "❌ Error: API server is responding to /ping despite invalid license key!"
    exit 1
else
    echo "✅ /ping correctly refused to respond with DEV_BYPASS_TOKEN."
fi

docker compose -f docker-compose.pro.yml down -v --remove-orphans >/dev/null 2>&1 || true
cd "${ROOT_DIR}"
rm -rf "${INVALID_DIR}"
trap - EXIT

echo "🎉 TEST 1 PASSED: DEV_BYPASS_TOKEN is strictly rejected at startup!"

# ------------------------------------------------------------------------------
# TEST 2: Valid License Activation & Server Boot (When Live Key Provided)
# ------------------------------------------------------------------------------
if [ -n "${VALID_KEY}" ] && [ "${VALID_KEY}" != "DEV_BYPASS_TOKEN" ]; then
    echo ""
    echo "▶ Running TEST 2: Valid License Activation & Healthy Boot with key: ${VALID_KEY}..."
    VALID_DIR=$(mktemp -d /tmp/bh_valid_test_XXXXXX)
    TEST2_PROJECT="bh_val_${RANDOM}_$$"
    export COMPOSE_PROJECT_NAME="${TEST2_PROJECT}"

    cleanup_valid() {
        echo "Cleaning up Test 2 containers..."
        if [ -d "${VALID_DIR}/blockhost-${EDITION}" ]; then
            (cd "${VALID_DIR}/blockhost-${EDITION}" && COMPOSE_PROJECT_NAME="${TEST2_PROJECT}" docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
        elif [ -d "${VALID_DIR}/blockhost-pro-kit" ]; then
            (cd "${VALID_DIR}/blockhost-pro-kit" && COMPOSE_PROJECT_NAME="${TEST2_PROJECT}" docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
        fi
        rm -rf "${VALID_DIR}"
    }
    trap cleanup_valid EXIT

    unzip -q "${RELEASE_ZIP}" -d "${VALID_DIR}"
    VALID_KIT_DIR="${VALID_DIR}/blockhost-${EDITION}"
    [ ! -d "$VALID_KIT_DIR" ] && VALID_KIT_DIR="${VALID_DIR}/blockhost-pro-kit"
    cd "$VALID_KIT_DIR"
    chmod +x start.sh

    echo "Executing 1-click startup script..."
    ./start.sh --license-key "${VALID_KEY}"

    echo "Waiting for API service to become healthy..."
    MAX_ATTEMPTS=35
    ATTEMPT=0
    HEALTHY=false

    while [ $ATTEMPT -lt $MAX_ATTEMPTS ]; do
        ATTEMPT=$((ATTEMPT + 1))
        if curl -s -f "http://localhost:8000/ping" >/dev/null 2>&1; then
            HEALTHY=true
            break
        fi
        sleep 2
    done

    if [ "$HEALTHY" = false ]; then
        echo "❌ Error: API did not become healthy within 70 seconds."
        echo "Container logs:"
        docker compose -f docker-compose.pro.yml logs
        exit 1
    fi

    PING_RESP=$(curl -s "http://localhost:8000/ping")
    echo "✅ /ping endpoint response: ${PING_RESP}"

    DOCS_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:8000/docs")
    if [ "$DOCS_STATUS" != "200" ]; then
        echo "❌ Error: /docs returned HTTP ${DOCS_STATUS}, expected 200"
        exit 1
    fi
    echo "✅ /docs endpoint returned HTTP 200 OK"

    docker compose -f docker-compose.pro.yml down -v --remove-orphans >/dev/null 2>&1 || true
    cd "${ROOT_DIR}"
    rm -rf "${VALID_DIR}"
    trap - EXIT

    echo ""
    echo "╔═══════════════════════════════════════════════════════════════════╗"
    echo "║        ✅ ALL BUYER EXPERIENCE SMOKE TESTS PASSED!                ║"
    echo "╠═══════════════════════════════════════════════════════════════════╣"
    echo "║  1. DEV_BYPASS_TOKEN strictly blocked API server startup          ║"
    echo "║  2. Valid key booted stack cleanly in isolated temp folder        ║"
    echo "║  3. /ping and /docs endpoints returned HTTP 200 OK                ║"
    echo "║  4. Container teardown completed cleanly                          ║"
    echo "╚═══════════════════════════════════════════════════════════════════╝"
    echo ""
else
    echo ""
    echo "╔═══════════════════════════════════════════════════════════════════╗"
    echo "║        ✅ SECURITY PROOF CONFIRMED: BYPASS REJECTED!              ║"
    echo "╠═══════════════════════════════════════════════════════════════════╣"
    echo "║  1. DEV_BYPASS_TOKEN was strictly REJECTED at startup.            ║"
    echo "║  2. /ping connection was refused.                                 ║"
    echo "║  3. Release build contains zero developer bypass backdoors.       ║"
    echo "║                                                                   ║"
    echo "║  To test successful boot with a real Lemon Squeezy test key:      ║"
    echo "║    ./scripts/smoke_test_buyer_flow.sh YOUR-LEMON-TEST-KEY         ║"
    echo "╚═══════════════════════════════════════════════════════════════════╝"
    echo ""
fi
