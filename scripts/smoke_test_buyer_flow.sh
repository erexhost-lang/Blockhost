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
RELEASE_ZIP="${ROOT_DIR}/dist/blockhost-pro-kit-v1.0.zip"
VALID_KEY="${1:-DEV_BYPASS_TOKEN}"

echo "================================================================="
echo " 🧪 BlockHost Pro — Buyer Experience End-to-End Smoke Test"
echo " Release ZIP : ${RELEASE_ZIP}"
echo " Test Key    : ${VALID_KEY}"
echo "================================================================="

if [ ! -f "${RELEASE_ZIP}" ]; then
    echo "Release ZIP not found. Building now..."
    python3 "${ROOT_DIR}/scripts/build_lemon_release.py"
fi

# ------------------------------------------------------------------------------
# TEST 1: Deliberately Invalid Key Rejection
# ------------------------------------------------------------------------------
echo ""
echo "▶ Running TEST 1: Invalid License Key Rejection..."
INVALID_DIR=$(mktemp -d /tmp/bh_invalid_test_XXXXXX)

cleanup_invalid() {
    echo "Cleaning up Test 1 containers..."
    if [ -d "${INVALID_DIR}/blockhost-pro-kit" ]; then
        (cd "${INVALID_DIR}/blockhost-pro-kit" && docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
    fi
    rm -rf "${INVALID_DIR}"
}
trap cleanup_invalid EXIT

unzip -q "${RELEASE_ZIP}" -d "${INVALID_DIR}"
cd "${INVALID_DIR}/blockhost-pro-kit"
chmod +x start.sh

# Run with fake key
echo "Starting container stack with invalid license key..."
./start.sh --license-key "INVALID-LEMON-KEY-999999" >/dev/null 2>&1 || true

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
    echo "✅ /ping correctly refused to respond with invalid key."
fi

docker compose -f docker-compose.pro.yml down -v --remove-orphans >/dev/null 2>&1 || true
cd "${ROOT_DIR}"
rm -rf "${INVALID_DIR}"
trap - EXIT

echo "🎉 TEST 1 PASSED: Invalid license keys are strictly rejected at startup!"

# ------------------------------------------------------------------------------
# TEST 2: Valid License Activation & Server Boot
# ------------------------------------------------------------------------------
echo ""
echo "▶ Running TEST 2: Valid License Activation & Healthy Boot..."
VALID_DIR=$(mktemp -d /tmp/bh_valid_test_XXXXXX)

cleanup_valid() {
    echo "Cleaning up Test 2 containers..."
    if [ -d "${VALID_DIR}/blockhost-pro-kit" ]; then
        (cd "${VALID_DIR}/blockhost-pro-kit" && docker compose -f docker-compose.pro.yml down -v --remove-orphans 2>/dev/null || true)
    fi
    rm -rf "${VALID_DIR}"
}
trap cleanup_valid EXIT

unzip -q "${RELEASE_ZIP}" -d "${VALID_DIR}"
cd "${VALID_DIR}/blockhost-pro-kit"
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
echo "║  1. Invalid key strictly blocked API server startup               ║"
echo "║  2. Valid key booted stack cleanly in isolated temp folder        ║"
echo "║  3. /ping and /docs endpoints returned HTTP 200 OK                ║"
echo "║  4. Container teardown completed cleanly                          ║"
echo "╚═══════════════════════════════════════════════════════════════════╝"
echo ""
