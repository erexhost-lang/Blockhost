# BlockHost production implementation status

**Product boundary:** BlockHost is a hosted company service. The first paid workflow targets small agencies managing multiple client apps under one operator account. Agency seats, client logins, global Vercel parity, and public VPS scale are later work.

This document separates code that now exists from launch conditions that still require infrastructure, customer evidence, or operator decisions. Code presence alone is not production readiness.

## Implemented in this repository

- Studio publishes now have a dedicated Node server runtime with `better-sqlite3`, fresh persistent `/data/db.sqlite3`, and optional `server/routes/` modules. Local workspace databases remain excluded from uploads. Core offers owner-checked SQLite info/table/query routes and enforces the configured storage ceiling.
- Node records can store WireGuard address and peer public key. Agent calls, wake forwarding, and app ingress prefer the overlay address; `REQUIRE_PRIVATE_NODE_INGRESS=true` fails closed when a node has no overlay address. Node bootstrap scripts bind agent listeners to loopback by default unless an operator supplies the private interface address.
- Core now has owner-scoped imported VPS records, status/event reads, and an SSH-key update path through the authenticated node agent. `scripts/import_legacy_vps.py` supports dry-run/apply with conflict reporting and preserves old app deployments as compatibility references.
- Core accepts the legacy VPS agent heartbeat/event WebSocket protocol for imported token hashes. Legacy Compose control actions still depend on the legacy service during migration.
- New public VPS orders remain disabled. The import and API work does not yet move recurring billing, provider retries, termination, or recovery jobs into Core.

- Wallet denomination is 100 credits per USD $1.00. Wallet mutations use an append-only credit ledger, with a versioned balance and ledger API. Existing blockcoin history is migrated and opening entries reconcile historical direct balance changes. Run `python scripts/report_credit_ledger_reconciliation.py` after migration and before accepting payments.
- Credit spend rejects insufficient balances and uses idempotency keys. Studio preflight no longer charges a second time; measured token usage is settled once through BlockHost.
- Paddle subscription events ignore older provider timestamps, track scheduled cancellation, preserve access until the paid-through date, and allow a seven-day grace after that date on payment failure. Subscription cancellation schedules the provider cancellation instead of locally downgrading immediately.
- Password reset is token-hashed, expires after one hour, revokes refresh tokens and PATs, and uses an enumeration-neutral response. Admin MFA enrollment and production TOTP enforcement are present. PATs support scopes and retain revocation.
- Production API rate limits fail closed when shared Redis is unavailable; development keeps its local fallback.
- Shared production app workers reject customer Dockerfiles and custom shell commands. This narrows build inputs but does not isolate package installation from the node host.
- Public VPS ordering and its plan catalog are disabled by default. The `PUBLIC_VPS_ORDERS_ENABLED` flag must remain off until recurring billing and supplier contribution margin are proven.
- Website pricing, wallet copy, and service-status page no longer claim global edge, measured uptime, enterprise SLAs, or team access that the code does not provide.
- Reseller software licensing has been removed. The internal managed VPS planning document is explicitly marked as historical and not a customer price list.

## Still blocks a public paid agency beta

1. **Isolated builds:** supported runtime builds still execute package installation in containers on a Docker host used by the agent. Package lifecycle code can be hostile. Production must use disposable isolated builders or VM-backed build workers before accepting arbitrary agency repositories. Do not claim production isolation from the current Docker build limits.
2. **GitHub agency workflow:** the existing webhook is a per-deployment push hook, not a GitHub App. Repository installation/selection, PR preview deployments and cleanup, commit status feedback, and safe production promotion still need implementation and staging verification.
3. **Atomic deployment:** current rollback starts another provisioning operation. It is not proven as an atomic traffic switch. Failed build and health-check paths, concurrent deployment ordering, immutable artifact retention, and promotion/rollback need fault-tested.
4. **Billing operations:** Paddle sandbox and production lifecycle must be run end to end. Verify webhook ordering/replay, payment failure recovery, cancellation grace, refunds, receipts/tax ownership, and ledger reconciliation. Confirm Paddle price IDs match public plan copy.
5. **Margin and VPS:** replace historical estimates with supplier invoices, observed resource use, payment/support costs, and tested recurring collection. Keep VPS out of broad public acquisition until per-SKU contribution margin and failed-provision compensation are measured.
6. **Operations:** use durable queue configuration, off-node backups and artifacts, disk alerts/quotas, database recovery, node replacement, and an external ingress appropriate to the selected provider. Run disposable fault drills and publish only measured RPO/RTO and service availability.
7. **Account security and support:** verify password reset delivery, enroll every production admin in MFA, confirm PAT scope enforcement for all routes, and staff abuse, billing, incident, and customer-data requests.

## Still blocks managed VPS and database launch

1. **WireGuard operations:** node identity/address storage and private address selection are implemented, but key generation, peer configuration, firewall policy, ingress participation, and staging connectivity checks still require infrastructure setup. Keep strict private ingress and VPS ordering closed until those checks pass.
2. **Public database gateway:** managed PostgreSQL and Redis still do not have the planned TLS gateway, unique external endpoint allocation, or direct-port exposure tests. Keep database containers private and do not publish external connection endpoints until the gateway is deployed and verified.
3. **Core VPS lifecycle:** the legacy importer and owner read/key paths exist, but Core ordering, billing event processing, provider lifecycle jobs, termination, interrupted-provisioning recovery, and reconciliation workers remain to be ported. Do not enable orders.
4. **Launch acceptance:** the focused code tests do not replace staging tests for overlay traffic, dynamic Caddy certificates, live Studio runtime builds, DB TLS clients, provider billing, or VPS recovery.

Use [the staging network and VPS acceptance gate](STAGING_NETWORK_AND_VPS_ACCEPTANCE.md) to collect the outstanding operator evidence. The Core order endpoint currently remains closed: it returns 403 by default, and even an enabled flag returns 503 until order creation is implemented.

## Beta exit evidence

Start with 3–5 small agencies. Record real deployment and rollback success, deploy time, incidents, support hours, per-account gross margin, and 30/60-day retention. Do not expand provider/region/team scope until these agencies repeatedly deploy and pay, and the blockers above have evidence-backed closure.
