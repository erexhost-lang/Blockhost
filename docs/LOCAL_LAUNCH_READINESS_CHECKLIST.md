# BlockHost Local Launch-Readiness Checklist

Use this checklist to separate what can be demonstrated on a development machine from what still needs staging infrastructure or a real operating business. A passing unit test is evidence for the tested code path, not proof of production readiness.

## Local checks

### Build and static quality
- [ ] Backend tests pass; record command, date, and failures.
- [ ] Website TypeScript check and production build pass.
- [ ] Database migrations upgrade a disposable local database from the previous supported schema.
- [ ] No secrets are committed; `.env` files and generated credentials are ignored.
- [ ] Production configuration rejects unsafe defaults and missing secrets.

### Customer hosting workflow
- [ ] Register, verify email, log in, log out, and password-reset flows behave correctly.
- [ ] Create an app from each supported source; invalid input fails with an actionable message.
- [ ] Build/deploy success, health-check failure, cancellation, restart, stop, and rollback are covered.
- [ ] Logs, deployment status, app URL, environment variables, and custom-domain instructions are usable.
- [ ] Users cannot read or change another user's deployments, databases, logs, secrets, or domains.

### Isolation and abuse controls (local approximation only)
- [ ] Runtime configuration uses non-root users, resource limits, dropped capabilities, read-only filesystem where supported, and no privileged mode.
- [ ] Docker socket and host filesystem are not exposed to customer workloads.
- [ ] Container network policy prevents unintended access to control-plane, metadata, and other tenants.
- [ ] Input, upload, log, API, and deployment rate/size limits are tested.
- [ ] Tests cover malicious image/config inputs and authorization boundary cases.
- [ ] Image scanning and vulnerability reporting have an explicit enforced policy (or are visibly marked not implemented).

### Data, billing, and recovery
- [ ] Database create/connect/rotate/delete paths are tested without exposing credentials.
- [ ] Backup creation, retention, encryption, and restore are exercised against disposable local data.
- [ ] Billing webhooks are tested for duplicates, reordering, invalid signatures, failures, retries, cancellation, and refunds.
- [ ] Ledger reconciliation passes; insufficient balance and duplicate spend requests cannot double-charge.
- [ ] Suspension and reactivation preserve data according to documented policy.

### Operations and UX
- [ ] Health/readiness endpoints and structured logs identify failures without logging secrets.
- [ ] Dashboard states cover empty, loading, success, partial failure, and actionable error cases.
- [ ] API docs and customer-facing plan/feature claims match implemented behavior.
- [ ] Domain search distinguishes available, taken, and unverifiable; purchase remains disabled until pricing/payment/order tracking work end-to-end.

## Requires a disposable staging VPS (not proven by local tests)

- [ ] Verify actual container isolation on the target kernel/runtime, including seccomp/AppArmor availability and effective policy.
- [ ] Attempt tenant-to-tenant network, filesystem, process, and resource-boundary escapes using disposable test workloads.
- [ ] Exercise CPU, memory, disk, inode, process, and bandwidth exhaustion; verify alerts and containment.
- [ ] Reboot host and restart Docker, API, workers, proxy, database, and monitoring; verify recovery and startup ordering.
- [ ] Migrate a running app and database between nodes; verify data consistency, DNS/traffic switch, health, and rollback.
- [ ] Fill a test disk and simulate node/network/registry/queue outages; verify alerting and customer-visible state.
- [ ] Restore an encrypted off-node backup onto a clean node and measure actual RPO/RTO.
- [ ] Confirm TLS issuance/renewal and custom-domain DNS behavior from outside the VPS.

## Requires live provider/business setup

- [ ] Run payment provider sandbox and then a controlled live transaction/refund; verify invoices, tax handling, webhook delivery, and reconciliation.
- [ ] Confirm supplier resale terms, current prices, contribution margin, service limits, and support obligations.
- [ ] Establish abuse, security incident, privacy/data request, billing dispute, and customer-support procedures with an accountable operator.
- [ ] Publish only evidenced backup, availability, support, and recovery commitments.
- [ ] Keep paid public VPS ordering, live domain registration, and customer production workloads disabled until their respective end-to-end checks pass.

## Result summary

| Area | Result | Evidence / notes |
|---|---|---|
| Backend tests | 161 passed, 1 skipped | `.venv311/bin/python -m pytest -q`; updated migration and runtime assertions now verify fail-closed migration and no added capabilities. |
| Frontend checks | Pass | `website` TypeScript check and `npm run build`; Next lint prompts for ESLint setup and is not configured. |
| Migrations | Pass on PostgreSQL 16; SQLite fails | Full `alembic upgrade head` succeeds on disposable local Postgres. Fresh SQLite fails at a PostgreSQL-specific `ALTER COLUMN` in an older migration; production requires PostgreSQL. |
| Local runtime smoke | Pass with limits | API starts on migrated Postgres and `/health` returns 200 (DB/disk healthy; Redis skipped). Compose config validates. Docker has AppArmor/seccomp/cgroup v2. A pre-existing local test container is non-root, unprivileged, capped for CPU/RAM/PIDs and drops caps, but also adds capabilities and has writable root FS; Docker uses runc, no gVisor. |
| Staging VPS | Not run | No VPS validation yet |
| Live commerce/operations | Not run | No live transaction or operating process validation |

**Launch decision:** Not launch-ready based on local evidence. The migration API intentionally fails closed until verified snapshot/cutover exists. The backend suite passes, but lint is not clean (repo-wide Ruff reported 1,292 findings), SQLite is not a supported fresh-migration path, and VPS isolation/recovery have not been tested on staging. Local success alone is not launch approval. A public paid beta requires staging evidence for isolation, recovery, and operations, plus an operator able to respond to customer and provider incidents.
