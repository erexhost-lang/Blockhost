# 🏷️ BlockHost Pro — Pricing, Licensing & Update Policy

### Transparent, 100% One-Time Purchase. No Hidden Subscriptions.

---

## 💎 The Business Model: True Self-Hosted Freedom

When you purchase the **BlockHost Pro Kit** on Lemon Squeezy:
- **One-Time Payment:** You pay once and own perpetual self-hosted access. There is **no recurring monthly fee** charged by BlockHost.
- **No SaaS Phone-Home Billing:** BlockHost does not track your servers, charge per-seat fees, or take cuts of your client hosting revenue.
- **The Only Network Call:** The only external network call the software makes is to the public Lemon Squeezy License API (`api.lemonsqueezy.com`) to activate, validate, or deactivate your license key.
- **72-Hour Offline Resiliency:** Once activated, a cryptographically signed HMAC token is cached locally. The software checks in at most once every 24 hours, and can run completely disconnected from the internet for up to 72 hours without interruption.

---

## 💻 What You Pay for Infrastructure (Direct to Your Vendors)

Because BlockHost Pro is 100% self-hosted on your own hardware, you pay your cloud providers directly:

| Component | Provider | Approximate Cost |
| :--- | :--- | :--- |
| **Compute / VPS** | Contabo, Hetzner, DigitalOcean, or your own homelab | \$4.00 – \$10.00 / month |
| **Domain Name** | Cloudflare, Namecheap, Porkbun | ~\$10.00 / year |
| **AI LLM APIs** | OpenRouter, Anthropic, or OpenAI | Pay-as-you-go (\$1–\$5/mo) |
| **BlockHost Platform** | **BlockHost Pro Kit** | **\$0 / month (Paid once)** |

---

## 🔄 Updates & Versioning Policy

1. **v1.x Lifetime Updates Included:** Every buyer receives access to all minor and patch releases in the v1.x series (e.g., v1.1, v1.2, security patches, bug fixes, and performance updates) at **no additional cost**.
2. **Re-Downloading Releases:** Whenever an update is released, you can download the updated `blockhost-pro-kit-vX.X.zip` directly from your Lemon Squeezy Customer Portal or Order Receipt email.
3. **Major Version Upgrades (v2.x):** If and when a major architectural re-write (v2.0) is released in the future, existing v1.x buyers will be offered an optional, discounted upgrade path. Your v1.x license remains valid and operational indefinitely.

---

## 🖥️ Server Activations & Migrations

- **Activation Quota:** Each commercial license key allows up to **3 concurrent server installations** (e.g., 1 Production Server, 1 Staging Server, and 1 Local Laptop Dev Environment).
- **Free Server Migration:** If you decommission or rebuild a server, simply run:
  ```bash
  python -m blockhost_backend.services.license_guard deactivate
  ```
  This immediately releases the activation slot on Lemon Squeezy so you can activate a new server without contacting support.

---

For licensing terms, read [`LICENSE-COMMERCIAL.md`](../LICENSE-COMMERCIAL.md).  
For questions or support, reach out with your Order ID to `support@blockhost.io`.
