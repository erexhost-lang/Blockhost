# BlockHost Edition Architecture & Audit: Personal vs. Reseller

**Document Status:** Approved by User with Specified Policy Decisions  
**Date:** October 18, 2026  
**Scope:** Complete classification of modules, routers, database tables, and CLI commands for Lemon Squeezy variants (`Personal` @ $29 vs `Reseller` @ $499+).

---

## 1. Executive Summary & Locked Decisions

BlockHost is a modern, self-hosted container and game server orchestration platform offering a Vercel-like experience (control plane API, `bh` CLI, automated Caddy dynamic ingress, worker agent nodes, managed databases, and multi-tenant capabilities).

BlockHost is sold on Lemon Squeezy as **one product with two purchase variants**:

1. **Personal Edition ($29, One-Time, Perpetual License):**
   - **Allowed Use:** Deploy own applications and direct client applications on self-managed infrastructure.
   - **Guarantees:** License key never expires. Clean, lean binary footprint (< 20 MB). Zero multi-tenant reseller overhead.
   - **Enforcement:** Enforced via build-time `EDITION = "personal"` constant inside compiled `.so`.
   - **Decisions Locked:**
     1. **Custom Domains:** **KEPT in Personal** (Option 1A). Direct client apps and own apps can bind custom domains with automated Caddy TLS.
     2. **Customer Registration:** **DISABLED in Personal**. The single owner account is bootstrapped via `ADMIN_EMAIL`. Public registration (`/auth/register`, `/auth/google`) is disabled in compiled code (not an env var).
     3. **Credits & OpenRouter Proxy:** **STRIPPED from Personal**. Personal edition uses direct buyer-supplied API keys (BYOK via env or `bh config set`). AutoHealer (regex-based) and `bh` CLI work directly with user keys without touching server credits. Node agent (`agent.py`) has zero credit/billing dependencies.
     4. **Worker Nodes:** **MANUAL REGISTRATION KEPT (Capped at 3 Nodes)**. Personal edition allows attaching up to 3 self-hosted VPS/metal nodes via registration token (`setup-agent-node.sh` / `install_user_vps.sh`). Node count cap (3) is enforced in compiled code. Automated cloud VPS purchasing (Contabo, Hetzner, AWS) is stripped.
     5. **White-Label Branding:** **RESELLER-ONLY**. Personal edition retains standard BlockHost branding.
     6. **Generated Schema:** Personal edition ships a generated `schema.py` containing ONLY the 19 core tables, completely omitting the reseller data model from the zip.

2. **Reseller Edition ($499+, One-Time, Perpetual License):**
   - **Allowed Use:** Operate a commercial hosting business providing services, VPS, and apps to third-party paying customers.
   - **Included Capabilities:** Everything in Personal plus multi-tenant customer signups, billing lifecycle (Stripe, Razorpay, Paddle), prepaid credit ledger (Blockcoins), spend caps, automated cloud node provisioning (Contabo API, Hetzner, AWS), live customer workload migration/evacuation, and white-label multi-domain branding.
   - **Protection:** Core proprietary orchestration modules (`deployments`, `node_migrator`, `billing_lifecycle`, `evacuator`, `license_guard`) are compiled into native C-extensions (`.so`) via Cython.

---

## 2. Reconciled Database Tables Audit (19 Core + 13 Reseller = 32 Total)

The database schema (`src/blockhost_backend/database/schema.py`) defines exactly **32 tables**.

### 2.1 The 19 Core Tables (Included in Both Editions)
1. `users` — Platform administrator / owner account (stores owner credentials, PATs, session state).
2. `refresh_tokens` — Session refresh tokens.
3. `personal_access_tokens` — Long-lived `bh_pat_` tokens for `bh login` & CI/CD.
4. `projects` — Workspaces organizing apps and databases.
5. `app_deployments` — Container deployments for own/client apps.
6. `deployment_revisions` — Git/upload build revisions and rollbacks.
7. `database_instances` — Managed PostgreSQL, Redis, MySQL/MariaDB instances.
8. `custom_domains` — Custom domain mappings with automated Caddy SSL (approved for Personal).
9. `servers` — Managed Minecraft game servers.
10. `server_collaborators` — Team members with access to owner's servers.
11. `bans` — In-game player bans and IP blocklist.
12. `backups` — Game server backup metadata and snapshots.
13. `backup_jobs` — Asynchronous backup job queue state.
14. `backup_schedules` — Cron schedules for automated backups.
15. `restore_jobs` — Asynchronous restore job state.
16. `nodes` — Worker nodes running workloads (capped at 3 for Personal).
17. `runtime_binaries` — Binary and JDK cache for server runtimes.
18. `audit_logs` — System administrative audit trail.
19. `failed_jobs` — Dead letter queue for background tasks.

### 2.2 The 13 Reseller-Only Tables (Stripped from Personal Edition)
1. `plans` — Multi-tenant game server subscription tiers.
2. `subscriptions` — Customer subscription status, Stripe/Paddle IDs, renewal dates.
3. `platform_plans` — SaaS platform tiers (Free, Pro, Enterprise).
4. `usage_periods` — Monthly billing cycles for customer metering.
5. `usage_events` — Metered usage events (CPU, RAM, bandwidth overages).
6. `transactions` — Payment transaction logs (Stripe, Razorpay, Paddle).
7. `billing_audit_logs` — Audit log for customer payment and billing events.
8. `processed_webhook_events` — Payment webhook idempotency ledger.
9. `blockcoin_ledger` — Prepaid credit wallet transactions and balances.
10. `model_prices` — LLM token pricing per credit.
11. `processed_spend_keys` — Idempotency spend keys for wallet debits.
12. `provider_node_pools` — Automated cloud VPS autoscaler pools.
13. `user_archives` — Customer workload archives for inter-node live migration/evacuation.

### 2.3 Foreign Key & Relationship Audit
- **Foreign Key Constraints:** **Zero** foreign keys point from any of the 19 core tables to any of the 13 reseller tables. Core tables only reference other core tables (`users`, `projects`, `nodes`, `servers`, `backups`, `app_deployments`).
- **ORM Relationships:** The only relationship on a core model pointing to a reseller table was `User.archives -> UserArchive`.
- **Personal Schema Generation:** In `build_lemon_release.py --edition personal`, a generated `schema.py` is written to the staging directory containing only the 19 core classes and enums. `User.archives` and all 13 reseller classes are omitted. The Personal package therefore contains zero reseller database definitions.

---

## 3. Module Cross-Imports & Clean Degradation Stubs

An audit of all core modules importing files on the strip list identified the following points, resolved with clean stubs or conditional guards:

| Core Caller File | Stripped Target Module | Resolution / Degradation Strategy |
|---|---|---|
| `api/deployments.py`, `api/databases.py`, `api/templates.py`, `api/domains.py` | `services.platform_billing` (`check_spend_cap`, `get_entitlements`, `usage_hard_cap_hit`) | In Personal, `services/plan_limits.py` provides clean stub functions: `check_spend_cap` is a no-op, `usage_hard_cap_hit` returns `False`, and `get_entitlements` returns full owner entitlements (unlimited apps/databases, custom domains enabled). |
| `api/servers.py`, `orchestrator/server_lifecycle.py` | `services.billing` (`ensure_active_subscription_for_start`, `BillingError`) | In Personal, `ensure_active_subscription_for_start` is a no-op (personal license never requires a recurring subscription to boot servers). |
| `api/servers.py` | `services.plan_limits` (`clamp_max_players`) | Clean fallback in `services/plan_limits.py` returns configured player slots without billing plan clamping. |
| `api/admin.py` | `services.cloud.cloud_provider` (`get_cloud_provider`) | Guarded by `if EDITION == "reseller":`. In Personal, cloud provider overview is omitted or returns `None`. |
| `api/auth.py` | `/auth/register` and referral economics | In Personal, `POST /api/auth/register` returns HTTP 403 ("Registration is disabled in Personal Edition. Use ADMIN_EMAIL to bootstrap owner access."). |
| `api/nodes.py` | `services.node_migrator` | In Personal, inter-node migration endpoints return HTTP 403 or are omitted. Manual node registration is capped at 3 in compiled code. |
| `services/auto_sleeper.py` | `services.node_rebalancer`, `services.platform_billing` | In Personal, cluster rebalancing and billing checks are guarded by `if EDITION == "reseller":`. |
| `services/background_workers.py` | `services.billing`, `services.node_rebalancer`, `services.platform_billing` | Subscription expiration, node rebalancing, and usage billing workers are guarded by `if EDITION == "reseller":`. |
| `services/startup.py` | `seed_platform_plans`, `seed_model_prices` | Guarded by `if EDITION == "reseller":`. Personal startup does not attempt to seed missing reseller tables. |
| `worker/tasks.py` | `process_subscription_expirations`, `close_overdue_usage_periods`, `_rebalance_cycle` | Tasks are guarded or no-ops when running in Personal mode. |
| `blockhost_agent/agent.py` | `blockhost_agent.evacuator` | Guarded imports in agent: `/agent/evacuation/*` endpoints return HTTP 404/501 when `evacuator` is absent in Personal. |

*Note on `services/node_provision.py`:* This module is **CORE**, not reseller-only. It performs two-phase remote node provisioning for game servers (syncing properties, binaries, and mods to connected agent nodes). It is retained in both editions.

---

## 4. Full Stripped Modules List (Personal Release Package)

The following 22 files and directories are completely stripped from `blockhost-personal-v1.0.zip` (neither `.py` nor `.so` will exist):

```text
src/blockhost_backend/api/billing.py
src/blockhost_backend/api/platform_billing.py
src/blockhost_backend/api/credits.py
src/blockhost_backend/api/credits_internal.py
src/blockhost_backend/api/servers_migration.py
src/blockhost_backend/api/google_auth.py
src/blockhost_backend/services/billing.py
src/blockhost_backend/services/platform_billing.py
src/blockhost_backend/services/openrouter_service.py
src/blockhost_backend/services/contabo_client.py
src/blockhost_backend/services/vps_bootstrapper.py
src/blockhost_backend/services/node_migrator.py
src/blockhost_backend/services/migration_guards.py
src/blockhost_backend/services/node_rebalancer.py
src/blockhost_backend/services/cloud/ (entire directory: aws_ec2.py, aws_provider.py, cloud_init.py, cloud_provider.py, contabo_provider.py, hetzner_provider.py)
src/blockhost_backend/orchestrator/billing_lifecycle.py
src/blockhost_agent/evacuator.py
src/update_paddle_prices.py
```

---

## 5. Build-Time Edition Constant & Compilation Strategy

1. **`src/blockhost_backend/edition.py`:**
   - Generated during release packaging by `scripts/build_lemon_release.py`:
     ```python
     EDITION = "personal"  # or "reseller"
     MAX_NODES = 3          # or None (unlimited in reseller)
     REGISTRATION_ENABLED = False  # or True in reseller
     ```
   - Compiled into binary native C extension (`edition.cpython-311-x86_64-linux-gnu.so` and `312`).
   - The `.py` and `.c` source files are deleted before archiving.
   - **No bypass:** `EDITION` is a compiled C constant and cannot be altered via `.env`, environment variables, or config files.

2. **Node Limit Enforcement:**
   - In `blockhost_backend/api/nodes.py` (and node registration handlers), registering a new node checks:
     ```python
     from blockhost_backend.edition import EDITION, MAX_NODES
     if MAX_NODES is not None:
         count = db.scalar(select(func.count(Node.id)))
         if count >= MAX_NODES:
             raise HTTPException(
                 status_code=403,
                 detail=f"Personal edition is limited to {MAX_NODES} nodes. Upgrade to Reseller for unlimited nodes."
             )
     ```

3. **Public Registration Disabled in Personal:**
   - In `blockhost_backend/api/auth.py`:
     ```python
     from blockhost_backend.edition import REGISTRATION_ENABLED
     if not REGISTRATION_ENABLED:
         raise HTTPException(
             status_code=403,
             detail="Public registration is disabled in Personal Edition. Owner account is managed via ADMIN_EMAIL."
         )
     ```
