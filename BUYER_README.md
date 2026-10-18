# 🚀 BlockHost Pro — Self-Hosted Commercial Kit
### Dead-Simple 60-Second Setup Guide (Linux, macOS, Windows)

Welcome to **BlockHost Pro**! This package contains the commercial, production-ready self-hosted orchestration engine and API gateway with proprietary binary optimizations and automated Lemon Squeezy license verification.

---

## ⚡ Prerequisites

All you need is **Docker** and **Docker Compose**:
- **Linux (Ubuntu/Debian/CentOS):** Docker Engine 24+ & Docker Compose v2 (`docker --version` and `docker compose version`)
- **macOS:** [Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/) (Apple Silicon or Intel)
- **Windows:** [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/) with WSL2 enabled

---

## ⏱️ 60-Second Quickstart

### Option A: Linux VPS or macOS (Terminal)

1. **Extract your download archive:**
   ```bash
   unzip blockhost-pro-kit-v1.0.zip
   cd blockhost-pro-kit
   ```

2. **Run the 1-click startup installer:**
   ```bash
   chmod +x start.sh
   ./start.sh --license-key YOUR_LEMON_SQUEEZY_LICENSE_KEY
   ```
   *(If you run `./start.sh` without arguments, it will interactively prompt you for your key).*

---

### Option B: Windows (PowerShell)

1. **Extract your download zip file** using File Explorer or PowerShell:
   ```powershell
   Expand-Archive -Path blockhost-pro-kit-v1.0.zip -DestinationPath blockhost-pro-kit
   cd blockhost-pro-kit
   ```

2. **Execute the PowerShell installer:**
   ```powershell
   .\start.ps1 -LicenseKey YOUR_LEMON_SQUEEZY_LICENSE_KEY
   ```
   *(Or run `.\start.ps1` to be interactively prompted).*

---

## ⚙️ What the Installer Automates

When `start.sh` or `start.ps1` executes, it automatically:
1. **Generates Cryptographic Secrets:** Creates a secure `.env` file with random high-entropy passwords for PostgreSQL (`POSTGRES_PASSWORD`), JWT auth (`JWT_SECRET`), and the internal agent communication token (`AGENT_SECRET`).
2. **Binds Your License:** Configures `BLOCKHOST_LICENSE_KEY` with your Lemon Squeezy activation key.
3. **Builds the Cython Production Stack:** Builds `Dockerfile.pro-release` compiling core orchestration modules into native C extensions (`.so`) for maximum speed and security.
4. **Starts All Services:** Spawns Postgres 16, Redis 7, database migrations, and the FastAPI backend.

---

## 🌐 Accessing Your Platform

Once the installer completes:

- **Web API & Dashboard:** [http://localhost:8000](http://localhost:8000) (or `http://YOUR_SERVER_IP:8000`)
- **Health Check:** `http://localhost:8000/ping`
- **Interactive OpenAPI Docs:** `http://localhost:8000/docs`

### Pair with BlockHost CLI:
```bash
bh login http://localhost:8000
bh status
```

---

## 🛡️ License & Activation Notes

- **One-Time Purchase:** No monthly fees to BlockHost. Get additional licenses or manage orders at: [https://blockhost.lemonsqueezy.com/checkout/buy/blockhost-pro](https://blockhost.lemonsqueezy.com/checkout/buy/blockhost-pro)
- **Activation Limit:** Your commercial license allows up to **3 concurrent active servers** (e.g., Production VPS, Staging, and Local Dev).
- **Moving Servers:** To decommission or move an activation to a new server, run:
  ```bash
  python -m blockhost_backend.services.license_guard deactivate
  ```
- **72-Hour Offline Resiliency:** Once activated, your server caches a signed validation token and re-validates at most once every 24 hours. Brief internet outages, DNS glitches, or maintenance windows will never interrupt your running server.
- **Support & Refunds:** Need assistance or want to claim your 14-day money-back guarantee? Contact support with your Lemon Squeezy Order Number at `support@blockhost.io`.

Refer to [`LICENSE-COMMERCIAL.md`](LICENSE-COMMERCIAL.md) for full licensing terms and [`docs/PRICING_AND_UPDATES.md`](docs/PRICING_AND_UPDATES.md) for update policies.
