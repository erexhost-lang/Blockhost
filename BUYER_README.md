# 🚀 BlockHost — Self-Hosted Commercial Kit
### Quickstart & Operator Guide (Personal & Reseller Editions)

Welcome to **BlockHost**! BlockHost is a high-performance, self-hosted container and application orchestration platform offering a modern Vercel-like developer experience paired with full control over your infrastructure.

BlockHost is sold on Lemon Squeezy as **one product with two purchase variants**:
- **Personal Edition ($29, Perpetual License):** Single owner platform for running your own apps, production side-projects, databases, and direct client websites on up to 3 worker nodes.
- **Reseller Edition ($499+, Perpetual License):** Commercial hosting platform for operating a multi-tenant hosting business with customer signups, billing lifecycle (Stripe, Razorpay, Paddle), prepaid credit ledger, cloud VPS auto-provisioning, and unlimited worker nodes.

---

## ⚡ Prerequisites

All you need is **Docker** and **Docker Compose**:
- **Linux (Ubuntu 22.04/24.04, Debian 12, CentOS):** Docker Engine 24+ & Docker Compose v2 (`docker --version` and `docker compose version`)
- **macOS:** [Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/) (Apple Silicon or Intel)
- **Windows:** [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/) with WSL2 enabled

---

## ⏱️ 60-Second Quickstart

### Option A: Linux VPS or macOS (Terminal)

1. **Extract your edition download archive:**
   ```bash
   # For Personal Edition:
   unzip blockhost-personal-v1.0.zip
   cd blockhost-pro-kit

   # For Reseller Edition:
   unzip blockhost-reseller-v1.0.zip
   cd blockhost-pro-kit
   ```

2. **Run the 1-click startup installer:**
   ```bash
   chmod +x start.sh
   ./start.sh --license-key YOUR_LEMON_SQUEEZY_LICENSE_KEY
   ```
   *(If you run `./start.sh` without arguments, it interactively prompts you for your key).*

---

### Option B: Windows (PowerShell)

1. **Extract your download zip file:**
   ```powershell
   Expand-Archive -Path blockhost-personal-v1.0.zip -DestinationPath blockhost-pro-kit
   cd blockhost-pro-kit
   ```

2. **Execute the PowerShell installer:**
   ```powershell
   .\start.ps1 -LicenseKey YOUR_LEMON_SQUEEZY_LICENSE_KEY
   ```

---

## 🔑 Initial Administrator Account & Bootstrap

### In Personal Edition:
Public customer registration is disabled in compiled code for security. Your single administrator/owner account is bootstrapped via `ADMIN_EMAIL` and `ADMIN_PASSWORD` in your `.env` file:
```bash
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=your_secure_password
```
When the container boots, the owner account is automatically created if it does not already exist.

### In Reseller Edition:
The initial platform administrator is also bootstrapped via `ADMIN_EMAIL`. In addition, public customer signups (`/api/auth/register`) and multi-tenant customer workspaces are active.

---

## 🖥️ Worker Node Setup

BlockHost supports attaching worker nodes (remote VPS or bare metal machines) to run container workloads and databases:

1. In the BlockHost web portal or CLI, generate a worker node token.
2. On your target worker VPS, run the agent installer:
   ```bash
   curl -sSL https://your-control-plane-domain.com/setup-agent-node.sh | bash -s -- --token YOUR_TOKEN
   ```
3. **Node Limits:**
   - **Personal Edition:** Connect up to **3 worker nodes**.
   - **Reseller Edition:** Connect **unlimited worker nodes** with optional automated Contabo, Hetzner, and AWS auto-provisioning.

### ⚠️ Security Notice: Docker Socket Access
The BlockHost worker node agent (`setup-agent-node.sh`) mounts the host Docker socket (`/var/run/docker.sock`) so that the agent daemon can build container images, spawn customer app containers, allocate ports, manage health checks, and stream build/runtime logs.

**What This Implies:**
- **Host Root Equivalence:** Mounting `/var/run/docker.sock` gives the container process direct control over the host Docker daemon, which is functionally equivalent to root access on that host.
- **Dedicated Worker VPS Recommendation:** Always run worker agents on dedicated VPS or bare-metal instances, never on a host that contains sensitive files, credentials, or databases outside the BlockHost container ecosystem.
- **Tenant Isolation:** Do not run untrusted third-party code on the same server running your control plane management services. Keep worker nodes segregated from control plane nodes.

---

## 🌐 Accessing Your Platform & CLI Pairing

Once the installer finishes:
- **API Gateway:** `http://localhost:8000` (or `http://YOUR_SERVER_IP:8000`)
- **Interactive OpenAPI Documentation:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/ping`

### Pairing with the `bh` CLI:
```bash
# Install or use the bh CLI binary
bh login http://YOUR_SERVER_IP:8000
bh status

# Deploy your first application
cd my-app
bh deploy
```

---

## 🛡️ License, Editions & Activation Policy

- **Variant-Bound Verification:** Each Lemon Squeezy license key is cryptographically bound to its specific edition variant (Personal or Reseller). Activating a Personal key on a Reseller build (or vice-versa) displays:
  > *"This key is for a different edition. Download the correct build from your Lemon Squeezy orders."*
- **Activation Limits:**
  - **Personal Edition:** Up to **3 concurrent server installations** (e.g., Production, Staging, Local Dev).
  - **Reseller Edition:** Up to **5 concurrent server installations** (e.g., Multi-region control planes, Staging, QA, Disaster Recovery).
- **Moving Servers:** To decommission or move an activation slot to a new server:
  ```bash
  python -m blockhost_backend.services.license_guard deactivate
  ```
- **72-Hour Offline Resiliency:** Once activated, a signed HMAC verification token is cached locally. The server checks in at most once every 24 hours and functions offline for up to 72 hours without disruption.
- **Refunds & Support:** All purchases include a 14-day money-back guarantee. Contact support with your Lemon Squeezy Order Number at `support@blockhost.io`.

Refer to [`LICENSE.md`](LICENSE.md) (`LICENSE-PERSONAL.md` or `LICENSE-RESELLER.md`) for full legal terms.
