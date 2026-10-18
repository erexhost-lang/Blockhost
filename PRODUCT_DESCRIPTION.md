# 🚀 BlockHost Pro Kit — Self-Hosted PaaS & Node Orchestrator
### The Commercial Kit for Developers, Agencies & Indie Hackers Who Want Their Own Cloud

Stop paying hundreds of dollars every month to Vercel, Heroku, or AWS for hosting personal apps and client projects.

**BlockHost Pro Kit** turns any cheap \$4–\$10/month VPS (or your local laptop) into a full-featured, multi-tenant deployment platform with automated SSL, managed Postgres, real-time telemetry, zero-downtime blue/green deploys, and an integrated vibe-coding IDE.

---

### 📦 What's Included in Your Download:

1. **BlockHost Pro Core Platform:**
   - High-throughput FastAPI control plane with Cython-compiled C extensions (`.so`) for maximum speed and security.
   - Automated Caddy reverse proxy with automatic Let's Encrypt wildcard SSL.
   - Instant Blue/Green zero-downtime deploy engine.
   - Built-in Managed Postgres & Redis orchestrators.
   - Cold backup evacuator with AES-256 encrypted archives and rsync/SFTP storage box streaming.
   - Contabo & Hetzner automated VPS provisioning and SSH bootstrapper.

2. **Interactive Developer Documentation & OpenAPI UI (`/docs`):**
   - Full Swagger UI for exploring, testing, and invoking every platform endpoint directly in your browser.
   - Complete OpenAPI schemas for seamless integration into CI/CD pipelines, GitHub Actions, and custom admin tooling.

3. **1-Command Multi-OS Installers:**
   - `start.sh` (Linux VPS, Ubuntu, Debian, CentOS, macOS).
   - `start.ps1` (Windows 10/11 with Docker Desktop & WSL2).
   - Automatic cryptographic secret generation for Postgres and JWT keys.

4. **Terminal CLI (`bh`):**
   - Deploy code directly from git or terminal with `bh deploy`.
   - Monitor system metrics, container logs, and database backups.

---

### 💻 System Requirements:

- **OS:** Linux (Ubuntu 22.04/24.04 recommended), macOS (Apple Silicon or Intel), or Windows (with Docker Desktop / WSL2).
- **RAM:** Minimum 2 GB RAM (4 GB recommended for production workloads).
- **Disk:** 10 GB free SSD storage.
- **Dependencies:** Docker Engine 24+ and Docker Compose v2.

---

### 💎 Pricing & Ownership Terms:

- **100% One-Time Payment:** No monthly subscriptions to BlockHost.
- **Run on up to 3 Servers Concurrently:** 1 Production VPS, 1 Staging server, and 1 Local workstation.
- **Server Migration:** Easily deactivate an old server with 1 command (`python -m blockhost_backend.services.license_guard deactivate`) to move to a new VPS anytime.
- **Lifetime v1.x Updates:** Includes all bug fixes, security patches, and minor feature updates in the v1.x series.
- **Your Infrastructure, Your Rules:** Host unlimited personal apps and client sites without per-seat or per-app platform fees.

---

### 🛡️ 14-Day Money-Back Guarantee:
If you cannot get BlockHost Pro running on your Docker environment or VPS within 14 days, send your Lemon Squeezy Order ID to `support@blockhost.io` and we will issue a full 100% refund — no questions asked.

License Terms: [Commercial License](LICENSE-COMMERCIAL.md) | Privacy: [Privacy Policy](PRIVACY.md)
