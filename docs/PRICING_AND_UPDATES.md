# 🏷️ BlockHost — Pricing, Licensing & Update Policy
### Personal vs. Reseller Editions (Lemon Squeezy Variants)

---

## 💎 Edition Comparison & Pricing

BlockHost is sold on Lemon Squeezy as **one product with two distinct variants**:

| Feature / Capability | Personal Edition ($29) | Reseller Edition ($499+) |
| :--- | :--- | :--- |
| **Pricing Model** | $29 one-time (Perpetual) | $499+ one-time (Perpetual) |
| **License Expiration** | Never expires | Never expires |
| **Target Audience** | Solo devs, homelabbers, direct client apps | Hosting businesses, MSPs, cloud providers |
| **Allowed Use** | Own apps & direct client applications | Reselling hosting to third-party paying users |
| **Public Customer Signups** | Disabled (Single owner via `ADMIN_EMAIL`) | Enabled (Multi-tenant public registration) |
| **Worker Node Limit** | Up to 3 nodes (manual registration) | Unlimited nodes (manual + automated) |
| **Automated Cloud VPS Provisioning** | Stripped | Contabo, Hetzner, AWS EC2 integrated |
| **Billing & Payments** | Stripped (No recurring platform fees) | Stripe, Razorpay, Paddle billing engines |
| **Credit System (Blockcoins)** | Stripped (Direct BYOK for AI agents) | Integrated prepaid wallet & metering |
| **Workload Evacuation & Live Migration** | Stripped | Zero-downtime inter-node evacuation |
| **Custom Domains & SSL** | Included (Automated Caddy SSL) | Included (Automated Caddy SSL) |
| **White-Label Branding** | Standard BlockHost branding | Full white-label branding rights |
| **Server Activations** | 3 instances (Prod, Staging, Dev) | 5 instances (Multi-region, Staging, DR) |

---

## 💻 Infrastructure Costs (Direct to Your Cloud Providers)

Because BlockHost is self-hosted on your own hardware or VPS, you pay infrastructure providers directly with zero markups or middleman fees:

| Component | Provider Options | Typical Cost |
| :--- | :--- | :--- |
| **Control Plane VPS** | Contabo, Hetzner, DigitalOcean, homelab | $4.00 – $10.00 / month |
| **Worker Node VPS** | Contabo Cloud VPS, Hetzner Cloud | $4.00 – $6.00 / node / month |
| **Domain Name** | Cloudflare, Namecheap, Porkbun | ~$10.00 / year |
| **AI LLM APIs** | OpenRouter, Anthropic, OpenAI (BYOK) | Pay-as-you-go ($1 – $5 / month) |
| **BlockHost Platform** | **Personal ($29) or Reseller ($499+)** | **$0 / month recurring** |

---

## 🔄 Updates & Versioning Policy

1. **v1.x Lifetime Updates Included:** Every buyer receives access to all minor and patch releases in the v1.x series (e.g., v1.1, v1.2, security patches, bug fixes, and performance updates) at **no additional cost**.
2. **Re-Downloading Releases:** Whenever an update is published, download the updated `blockhost-personal-vX.X.zip` or `blockhost-reseller-vX.X.zip` directly from your Lemon Squeezy Customer Portal or Order Receipt email.
3. **Upgrading from Personal to Reseller:** If you start with Personal Edition ($29) and later decide to launch a commercial hosting business, you can upgrade to Reseller Edition by paying the price difference via Lemon Squeezy customer support.
4. **Major Version Upgrades (v2.x):** If a major architectural revision (v2.0) is released in the future, existing v1.x buyers will be offered an optional, discounted upgrade path. Your v1.x license remains valid and operational indefinitely.

---

## 🖥️ Server Activations & Migrations

- **Activation Quotas:**
  - **Personal:** Up to **3 concurrent server installations**.
  - **Reseller:** Up to **5 concurrent server installations**.
- **Moving Servers:** To decommission an old server and free up an activation slot:
  ```bash
  python -m blockhost_backend.services.license_guard deactivate
  ```
- **72-Hour Offline Resiliency:** Signed license tokens are cached locally and check in at most once every 24 hours. Offline grace allows running without internet for up to 72 hours.

For legal terms, refer to [`LICENSE-PERSONAL.md`](../LICENSE-PERSONAL.md) or [`LICENSE-RESELLER.md`](../LICENSE-RESELLER.md).
