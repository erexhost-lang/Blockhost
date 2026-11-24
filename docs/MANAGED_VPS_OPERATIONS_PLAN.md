# Blockhost Cloud VPS — Managed VPS Operations Plan

> Internal planning document. The provider prices and margin figures below are historical estimates, not a current customer offer. Verify supplier invoices, recurring collection, support, backup, and failure costs before publishing or selling a VPS SKU.

Date: 2026-10-04 · Status: planning only · Owner: @seems

## 1. Product & locked decisions

**Service concept:** Managed VPS, operated as **Blockhost Cloud VPS** (blockhost.io).
Customers get a full VPS (root SSH + IP + own OS, like an EC2 instance / droplet) PLUS a
management layer: one-click app deploys, patching, firewall management, backups, monitoring,
dashboard, support. Contabo is invisible — we are the hosting company, they are the supplier.

| Decision | Choice |
|---|---|
| Underlying infrastructure | Contabo Cloud VPS (buy retail unit per customer order, no hypervisor ops) |
| Model | Cloudways model — value-added retail, not slicing |
| Currency | USD base pricing everywhere; INR is a display-only toggle at daily rate |
| Billing | Paddle subscriptions (USD) + prepaid Blockhost credits fallback; no free tier |
| Accounts & wallet | Blockhost backend stays the source of truth (JWKS identity + credits spend API) |
| Game-server product | Dead — do not carry servers/mods/versions code forward |
| Phase-2 scale path | Own Hetzner auction metal nodes behind the same provider abstraction |

## 2. Pricing & SKUs (v1)

Formula: retail = 2.2–2.5 × Contabo cost, rounded to .99. IPv4 is included free per
Contabo instance, so no IPv6-only tier needed (unlike the metal model).

| SKU | Contabo product | Cost | Our price | Margin |
|---|---|---|---|---|
| Starter | Cloud VPS 4 (4c/8GB/100GB SSD) | $6.23 | $14.99 | ~58% |
| Growth | Cloud VPS 6 (6c/12GB/200GB SSD) | $8.50 | $19.99 | ~57% |
| Pro | Cloud VPS 8 (8c/24GB/300GB SSD) | $15.86 | $39.99 | ~60% |
| Scale | Cloud VPS 12 (12c/48GB/400GB SSD) | $28.32 | $64.99 | ~56% |
| Pro NVMe (later) | VPS Plus 8 (8c/24GB/450GB NVMe) | $39.65 | $89.99 | ~56% |

Every tier includes: daily app-level backups, firewall management, monitoring + alerts,
patching, one-click apps, git deploys. Bandwidth overage metered into `usage_events`.

## 3. Architecture

Three deployables, one new repo + existing blockhost:

```
Customer ── Next.js dashboard (new, monochrome per brand rules)
              │ HTTPS
              ▼
        vps-control (NEW FastAPI service, repo: ~/blockhost-vps)
              │ auth: verify JWT via blockhost JWKS endpoint
              │ wallet: blockhost /api/credits/internal spend (idempotent)
              │
              ├── ContaboProvider (extended from blockhost's existing 99-line impl)
              │      api.contabo.com: create/delete/resize/list instances, get IP + root creds
              │
              ├── bootstrap worker (asyncssh): harden SSH, install vps-agent, baseline nftables
              │
              └── vps-agent registry (websocket, same pattern as blockhost node agent)
                     ▲
        Each customer VM runs vps-agent (systemd, phones home)
```

**Reuse from blockhost (copy + adapt, do not depend on game code):**
- `services/cloud/contabo_provider.py` — OAuth2 token flow works; extend with
  get instance details/IP, root password retrieval, resize, delete, list
- `/api/jwks` — unified identity (Studio already validates against this)
- credits internal spend API — idempotent, overdraft clamped
- Legal docs (ACCEPTABLE-USE.md, DMCA-IP-POLICY.md, TERMS/PRIVACY/REFUND) — adapt for VPS
- Paddle webhook + pack mapping patterns from `api/credits.py`

**Drop entirely:** servers/mods/versions/nodes game models.

## 4. Data model (vps-control, alembic from day one)

```python
class VpsPlan:        # sku, contabo_product_id, vcpu, ram_gb, disk_gb, nvme, price_cents_usd,
                     # price_credits, active
class VpsInstance:    # id, user_id, plan_id, contabo_instance_id, region, ipv4,
                     # state, agent_token_hash, agent_last_seen, created_at
                     # state ∈ ordering|provisioning|bootstrap|active|suspended|destroying|terminated|failed
class BootstrapJob:   # instance_id, attempts, state, log_tail
class AppDeploy:      # instance_id, kind (compose|image|git), source_ref, domain, tls_status, state
class InstanceEvent:  # instance_id, type, payload, ts  (audit trail for support + abuse evidence)
class AbuseReport:    # source (contabo_email|agent_flag|manual), instance_id, category,
                     # raw, status, deadline_at
```

## 5. Order → ready flow (the money path)

1. Customer pays (Paddle checkout or credits balance reserve — idempotent spend key
   `vps:{instance_id}:first`)
2. `vps-control` creates DB row `ordering`, picks region, calls Contabo create instance
3. Poll Contabo until IP + root credentials available (typ. 2–10 min; page shows progress)
4. Bootstrap worker SSHes in (asyncssh): disable password auth + root password login,
   install our SSH key, install `vps-agent` via systemd unit, apply baseline nftables
   (deny in, allow SSH), set hostname `vps-xxxx.blockhost.cloud`
5. Agent registers over websocket (token from bootstrap) → state `active`
6. Customer email/dashboard: IP, root instructions, console tips
7. Failure at any step → auto-refund credits / cancel Paddle sub + alert to admin
   (Telegram) + `failed` state with retry button

Monthly: renewals bill via Paddle; credits users must top up — grace 3 days → `suspended`
(VM stopped, data kept) → destroy at +30 days with two warnings.

## 6. vps-agent v1 scope (in-VM, systemd, ~600 lines)

- Register + heartbeat (websocket, reconnect with backoff, token auth)
- Metrics push 60s: CPU, RAM, disk, network (per-interface), top processes
- Docker + docker-compose presence (install if missing)
- Deploy executor: pull compose bundle from control plane, up/down/restart, env + secrets
- Caddy sidecar for reverse proxy + automatic Let's Encrypt per customer domain
- Firewall apply: nftables ruleset from control plane (SSH always allowed)
- Patch policy: unattended-upgrades + scheduled reboot window, version reporting
- Log tail endpoint for dashboard (last N lines, per unit)
- Honest limitation: customer owns root and can kill the agent. Acceptable at launch;
  the metal phase (§10) fixes visibility permanently.

## 7. Abuse & security stack

**Signup gates:** paid only, Paddle fraud screening, email verify, manual review of first
instance per account (admin queue), AUP with explicit crypto-mining ban accepted at signup.

**Detection:** agent metrics flag `cpu_avg_24h > 90%` → review queue; Contabo abuse
emails (IMAP poll of abuse@ inbox) parsed → auto-linked to instance by IP → dashboard
queue with deadline countdown (Contabo typically 24–48h).

**Enforcement:** high-confidence (mining/spam categories) → auto-suspend via Contabo API
(customer can't wipe evidence) + snapshot of last agent state + email. Strikes: warning →
suspend → terminate + ban. Check IPs against blacklists before reuse.

**Upstream protection:** unhandled abuse past deadline risks the whole Contabo account —
the pipeline above IS the mitigation. Alert us (Telegram) on any report older than 12h.

## 8. Build phases

**Phase 0 — Verify supplier (2–3 days)**
- [ ] Contabo account + API credentials; READ their current ToS/AUP on reselling; note abuse SLA
- [ ] Test their API end-to-end with the existing provider code: create 1 real VPS, get IP +
      root creds, destroy it. Record actual provisioning latency
- [ ] Confirm image list + whether user-data/cloud-init is supported (decides bootstrap method:
      cloud-init preferred, SSH fallback is the default plan anyway)
- [ ] Buy/verify `blockhost.cloud` subdomain or path on blockhost.io
- Exit: one real Contabo VPS created + destroyed through our code, latency measured

**Phase 1 — vps-control MVP (week 1)**
- [ ] New repo `~/blockhost-vps`: FastAPI skeleton, config, alembic, JWKS auth dependency
      (copy Studio's `blockhost_jwks.py` pattern), credits-spend client
- [ ] Extended ContaboProvider + httpx-mock tests
- [ ] Schema from §4 + provisioning state machine from §5 (no bootstrap yet — manual SSH test)
- [ ] CLI admin command: `vpsctl create --plan starter --user <id>` end-to-end with credits billing
- Exit: an instance bills, provisions, and is tracked DB→Contabo→DB

**Phase 2 — Bootstrap + agent v1 (week 2)**
- [ ] Bootstrap worker (asyncssh + retries + log tail into BootstrapJob)
- [ ] vps-agent v1 per §6 (register, heartbeat, metrics, firewall, patches, deploy compose)
- [ ] Dashboard v1 (Next.js): list instances, state, metrics graphs, power, deploy button,
      firewall toggles, "SSH: ssh root@ip" instructions. Monochrome zinc/black/white only
- Exit: buy → ready → deploy a WordPress compose → see graphs, fully through the UI

**Phase 3 — Commerce + safety (week 3)**
- [ ] Paddle products for the 4 SKUs + webhook → provision flow (reuse blockhost patterns)
- [ ] Suspend/resume/terminate lifecycle + nonpayment ladder + grace logic
- [ ] Abuse pipeline §7 (IMAP parser, queues, auto-suspend, Telegram alerts)
- [ ] Legal pages adapted, pricing page with USD default + INR display toggle (daily rate)
- [ ] support@ + abuse@ mailboxes, auto-ack, status page (Uptime Kuma)
- Exit: a fake abuse email suspends the right instance automatically

**Phase 4 — Beta + launch (week 4)**
- [ ] App template catalog v1: wordpress, ghost, n8n, postgres, static/next.js (compose files)
- [ ] Onboarding runbook + on-call cheatsheet (provisioning stuck, abuse, Contabo outage)
- [ ] 5–10 beta users (charge $1 first month), fix what breaks, gather provisioning stats
- [ ] Public launch: pricing page live, `bh vps create/list/ssh` in the CLI (stretch)
- Exit: first stranger pays $14.99 and gets a working managed VPS without our intervention

## 9. Testing

- Unit: provider + state machine + billing reserve/refund with mocked Contabo/Paddle (respx)
- Integration: nightly job against ONE real Contabo instance (create → bootstrap → agent
  registers → destroy); alerts if it drifts (this is also our uptime canary for their API)
- E2E: order→ready timer logged per instance (target p50 < 10 min); failure-refund path tested
- Agent: VM smoke via local QEMU/libvirt image before real deploys

## 10. Scale trigger — when to add our own metal

Move a tier to Hetzner auction nodes (Proxmox, own IP pools, hypervisor-side abuse
visibility, ~$0.50–0.63/GB effective with oversubscription) when ANY of:
- >100 active instances (Contabo per-unit cost premium > cost of running Proxmox + on-call)
- Abuse volume > 2 incidents/week (we need bridge-level visibility)
- Contabo raises prices > 15% or adds resale restrictions
The provider abstraction keeps both sides swappable per tier.

## 11. Costs to launch

~$50 + time: 1 Contabo test instance ($7), domain/DNS (~$10), Paddle (no fixed fee,
~5%+50¢), Uptime Kuma on existing infra, Telegram alerts free. Biggest real cost: 3–4
weeks of build time.

## 12. Success metrics (first 60 days)

- ≥25 paying instances, gross margin ≥55%
- Order→ready p50 < 10 min, provisioning failure rate < 2%
- Zero unhandled abuse reports past Contabo deadline
- Churn < 8%/mo; ≥1 customer deploying apps they didn't hand-configure
