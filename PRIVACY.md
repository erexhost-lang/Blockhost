# 🔒 BlockHost Pro — Privacy Policy & Data Disclosure

**Effective Date: 2026**

BlockHost is built on the philosophy of **self-hosted data ownership and privacy**. When you run BlockHost Pro on your own infrastructure, you own your data, your databases, your traffic, and your customer information.

---

## 📡 What the Software Communicates with External Servers

The only network requests made by the core BlockHost software to external BlockHost-controlled infrastructure are for **commercial license verification**:

### 1. Lemon Squeezy License Verification API
- **Endpoint:** `https://api.lemonsqueezy.com/v1/licenses/*`
- **When Called:**
  - Upon server startup (`lifespan` hook in FastAPI).
  - Periodic online re-validation (at most once every 24 hours).
  - Explicit manual deactivation (`bh license deactivate` or python CLI).
- **Exact Payload Sent:**
  - `license_key`: Your Lemon Squeezy license key string.
  - `instance_name`: A deterministic string composed of your server hostname and a one-way SHA-256 non-reversible hash of your machine ID (e.g., `prod-server-3b8f1a2c9d4e5f60`).
  - `instance_id`: The identifier returned by Lemon Squeezy during activation (for validate/deactivate requests).
- **What is NEVER Sent:**
  - ❌ No source code, project files, or Git repositories.
  - ❌ No database credentials, passwords, or connection strings.
  - ❌ No user data, client information, or application telemetry.
  - ❌ No HTTP request payloads or visitor traffic logs.
  - ❌ No hardware inventory, MAC addresses in plain text, or IP logs.

---

## 🛡️ Zero Tracking & Zero Telemetry

- **No Third-Party Analytics:** BlockHost Pro contains zero Google Analytics, Mixpanel, Segment, Sentry, or tracking cookies in the backend orchestrator.
- **Local Observability:** All Prometheus metrics, access logs, and health checks are published strictly to your local container network.
- **72-Hour Offline Resiliency:** You can run BlockHost Pro completely air-gapped or disconnected from the internet for up to 72 hours using the cryptographically signed local cache.

For questions regarding our privacy practices, contact `privacy@blockhost.io`.
