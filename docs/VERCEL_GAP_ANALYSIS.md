# BlockHost vs the Vercel ecosystem: honest gap analysis

**Audit date:** 2026-10-19  
**Scope:** BlockHost backend in this repository, [`Tiaga`](../../Tiaga), [`BlockHost Studio`](../../trivia/blockhost-studio), and [`blockhost-vps`](../../blockhost-vps).  
**Method:** source inspection and read-only local runtime inspection. This is not a penetration test, restore drill, production configuration audit, or independent verification of the public service. Anything not demonstrated by code/runtime evidence is marked **UNVERIFIED**. Vercel claims below link to its current official documentation or pricing page.

## Executive summary

### Top 10 strengths

1. **A real hosting control plane exists.** Users can create deployments, upload source, configure environment variables, inspect revisions/logs/metrics, stop/restart, and request rollback (`src/blockhost_backend/api/deployments.py`: `create_deployment`, `upload_deployment_source`, `update_env_vars`, `rollback_deployment`, `get_deployment_logs`, `get_deployment_metrics`).
2. **Long-running container workloads are a coherent product fit.** Docker runtime uses memory/CPU limits and drops Linux capabilities (`src/blockhost_backend/runtime/docker_runtime.py`). That is useful for apps that do not fit a short-lived function model.
3. **Managed databases and backups are present in the API surface.** Database create/lifecycle and backup/restore endpoints exist (`api/databases.py`, `api/databases_backups.py`). Successful customer recovery is **UNVERIFIED**.
4. **Usage metering and caps are designed into PaaS billing.** `services/platform_billing.py` meters reserved RAM-hours and network receive bytes, computes overage, and has a default $50 paid-plan cap and warning/suspension flow.
5. **Credit spending has a useful idempotency primitive.** Internal credit spend endpoints lock the user row and record `ProcessedSpendKey` (`api/credits_internal.py:spend_credits`, `spend_flat_credits`).
6. **Paddle webhook verification is implemented.** `api/billing.py:verify_paddle_signature` validates timestamped HMAC signatures; webhook event records are used for replay protection.
7. **Authentication has more than a prototype login.** Email verification, Google OAuth, refresh rotation, logout-all, and hashed one-time-displayed PATs exist (`api/auth.py`).
8. **Node operations have meaningful controls.** Node registration/approval, heartbeat, token rotation, drain/undrain, migration, and admin evacuation routes are present (`api/nodes.py`, `api/admin.py`). Function presence does not prove recovery works.
9. **Studio has a complete product-shaped path.** Prompt/chat, isolated project workspaces, preview, version history, and a deploy path into BlockHost APIs exist (`blockhost-studio/backend/trivia/api/chat.py`, `api/projects.py`).
10. **Tiaga is a real multi-purpose CLI.** The current `--help` lists chat, deploy, dev, env, link, login, logout, logs, projects, pull, push, resume, up, and whoami.

### Top 10 gaps

1. No evidenced production Git-provider installation and automatic preview deployment per pull request. The app webhook is not a Git integration product.
2. Deployment history exists, but rollback performs a new build/provision operation; no evidence of instant traffic-pointer rollback or promotion.
3. One Caddy ingress and one control-plane API deployment are single points of failure in the default production compose file.
4. Default Redis is volatile and explicitly configured without AOF; rate-limit fallback becomes per-process when Redis is down.
5. Pro advertises “Team collaboration” and `teams: true`, but app ownership is user-based and no PaaS organization/invitation/role model was found.
6. No evidence of a global edge network, image optimization pipeline, multi-region routing, or customer-configurable regions.
7. Observability is logs and basic container metrics, not a demonstrated customer-grade alerting/tracing/status product.
8. Billing is split among subscription billing, platform usage billing, Blockcoin, AI credits, and a separate VPS control plane. The CLI describes one credit as $1 while backend credit endpoints report a `usd_value` based on one credit = $0.01. This is a launch-blocking unit ambiguity.
9. Current plan limits and public product claims are not proven to be enforced uniformly at runtime. The Pro plan’s $20 monthly charge and $20 usage credit make unit economics dependent on actual resource cost and credit semantics.
10. No local chaos test could safely be run: the current Docker host has non-test app/customer and Studio proxy containers running, rather than an isolated disposable BlockHost stack.

### Five risks that could kill the business

1. **Lost money or customer disputes from unclear credits and billing semantics.** Resolve the unit definition, ledgers, monthly charge lifecycle, invoices/tax/refunds, and failed-payment behavior before taking payment.
2. **One infrastructure failure takes down deploys and traffic.** The default stack has one API, one worker service, one Caddy, and one Postgres primary; no tested failover was demonstrated.
3. **Tenant escape or a compromised host through build execution.** User-controlled Dockerfiles/dependencies are executed on worker nodes. Container limits help, but host/kernel/Docker isolation and build-vs-runtime separation are not proven sufficient for hostile tenants.
4. **A promise customers interpret as production-grade service without matching recovery evidence.** Evacuation, backups, restore, and node-loss behavior are implemented in pieces but were not exercised here.
5. **Trying to compete as “Vercel, but smaller” before a differentiated wedge is reliable.** Vercel has a mature Git preview workflow, global edge, integrations, and trust/compliance surface; BlockHost cannot credibly match that near term.

## 1. Feature matrix

Vercel’s current plan and feature descriptions are on its [pricing page](https://vercel.com/pricing). Its Git integration creates deployments on pushes and previews for pull requests with unique URLs ([Git docs](https://vercel.com/docs/git), [GitHub integration](https://vercel.com/docs/git/vercel-for-github)). Every Vercel comparison below refers to these linked official docs, not an assumption that each feature is available on every Vercel plan.

| Area | Vercel capability | BlockHost status and code evidence | Public-launch severity |
|---|---|---|---|
| Git integration, monorepos, PR previews | Git provider integrations trigger deployments on pushes/PRs; previews receive URLs. Vercel documents GitHub, GitLab, Bitbucket, Azure DevOps and monorepo settings ([Git](https://vercel.com/docs/git)). | **PARTIAL.** `api/deployments.py:github_webhook` accepts a deployment webhook/token/signature and dispatches a build. Tiaga `deploy` uploads source; Studio has GitHub push support in `blockhost-studio/backend/trivia/api/projects.py`. No evidenced GitHub App installation flow, repository/branch binding UI, PR checks/comments, per-PR deployment lifecycle, GitLab integration, or monorepo root/build configuration. | **Blocker** for claiming Vercel parity; **major** for a narrow upload/CLI beta. |
| Build system | Vercel detects frameworks, supports build settings/caching, and gives deployment/build logs ([Builds](https://vercel.com/docs/deployments/builds)). | **PARTIAL.** Agent has GitHub and source-upload build routes (`src/blockhost_agent/agent.py:build_github_deployment`, `build_uploaded_deployment`). Docker build logs and deployment logs exist. Build framework/config appears less opinionated and is not shown to have remote build cache, resource quotas, reliable hard timeouts, or disposable isolated builders. User Dockerfiles/dependency hooks execute on worker nodes. | **Major.** |
| Runtime types | Vercel supports static assets, Node/Python/etc. functions, Edge Runtime, and Cron ([Runtimes](https://vercel.com/docs/functions/runtimes), [Cron](https://vercel.com/docs/cron-jobs/usage-and-pricing)). | **PARTIAL.** BlockHost’s primary runtime is long-lived Docker containers with a configured port, env, CPU/RAM and volume. WebSocket proxy routes exist for deployed logs; arbitrary app WebSocket reachability is **UNVERIFIED**. No first-class static hosting/CDN product, serverless/edge function runtime, or customer cron product was found in the reviewed product APIs. | **Major** for general Vercel substitution; long-running containers are a possible niche. |
| Rollback, promote, blue/green | Vercel documents instant rollback and rolling releases ([Rollback](https://vercel.com/docs/deployments/rollback-production-deployment), [Rolling releases](https://vercel.com/docs/rolling-releases)). | **PARTIAL.** Revisions and a rollback route exist (`api/deployments.py:rollback_deployment`). Rollback selects an earlier successful revision, changes the image, sets state to building, and dispatches provisioning. That is not evidenced as instant traffic-pointer rollback. No separate preview-to-production promotion command/API was found. Blue/green is not verified as an atomic router switch. | **Major.** |
| Domains/TLS | Vercel verifies DNS, provisions TLS and supports domain configuration/redirects ([Custom domains](https://vercel.com/docs/domains/set-up-custom-domain)). | **PARTIAL.** `api/domains.py` attaches and verifies domains, then registers Caddy ingress and marks `ssl_active`. That flag follows DNS verification and does not independently prove certificate issuance or renewal succeeded. Wildcards, redirects, apex/www normalization and domain transfer UX are **UNVERIFIED**. DNS instructions include CNAME/TXT. | **Major.** |
| Global CDN, caching, image optimization, regions | Vercel delivers through global points of presence and documents edge caching/image optimization; features and limits depend on plan ([Pricing](https://vercel.com/pricing), [Image Optimization](https://vercel.com/docs/image-optimization)). | **MISSING / UNVERIFIED.** The default deployment path uses Docker containers behind one Caddy ingress; no CDN or image transformation service was evidenced. Current deployed region count and customer routing are **UNVERIFIED**. Inference: higher latency for distant users, regional outage exposure, and origin bandwidth costs; no global cache reduces both performance and origin protection. | **Blocker** for global-edge claims; **major** for globally distributed app customers. |
| Environment and secrets | Vercel provides project/team scoped variables per Production/Preview/Development/Custom environment, encrypted at rest, with branch targeting ([Environment variables](https://vercel.com/docs/environment-variables)). | **PARTIAL.** `AppDeployment.env_vars` uses `EncryptedJSON`; API has GET/PUT/DELETE env routes and env change triggers redeploy (`api/deployments.py`). There is no demonstrated per-branch/per-preview scoping, secret rotation workflow, audit of reads, or zero-downtime rotation. GET supports an explicit reveal/decrypt mode; protect that endpoint and verify access logging. | **Major.** |
| Observability | Vercel has deployment/runtime logs, metrics, spend/usage tools and integrations ([Observability](https://vercel.com/docs/observability), [Runtime logs](https://vercel.com/docs/logs/runtime)). | **PARTIAL.** API exposes runtime logs, WebSocket log streaming and basic metrics (`api/deployments.py:get_deployment_logs`, `get_deployment_metrics`). No customer-configurable alerts, distributed traces, durable log retention guarantees, incident status page, or platform-level SLO dashboards were evidenced. | **Major.** |
| Data products | Vercel offers integrations/marketplace for databases and storage, plus Blob ([Storage](https://vercel.com/docs/storage), [Marketplace storage](https://vercel.com/docs/marketplace-storage), [Blob](https://vercel.com/docs/vercel-blob)). | **PARTIAL.** BlockHost manages Postgres/MySQL/Redis containers and has backup/restore APIs (`api/databases.py`, `api/databases_backups.py`). There is no evidenced managed KV, object/blob product, connection pooler in the default stack, point-in-time restore, or tested customer DB restore. A PgBouncer HA overlay exists but still requires manual database failover (`deploy/docker-compose.ha.yml`). | **Major.** |
| Teams/RBAC/SSO | Vercel supports team workspaces and plan-gated access/security controls including SAML on higher plans ([Pricing](https://vercel.com/pricing), [SAML](https://vercel.com/docs/saml)). | **MISSING for PaaS teams.** Plan seed says Pro `teams: true` and advertises “Team collaboration,” but deployments/projects are owner-user scoped and no PaaS org membership/invitation/RBAC model was found. Minecraft server collaborators are a separate product. No customer SSO/SAML or PaaS MFA enforcement was evidenced. | **Blocker** for the advertised Pro team feature; **major** for agency/team sales. |
| DX/docs/templates/CLI/API/IaC | Vercel has CLI, API, framework docs, templates, Terraform provider and integrations. | **PARTIAL.** Tiaga `--help` confirms a usable CLI and BlockHost has templates/API docs. Missing CLI surfaces include domains, rollback, promote, inspect, teams, alias, and deployment-target selection. No official SDK or Terraform/IaC provider was found. Error consistency and installer experience are **UNVERIFIED**. The CLI configuration default is `https://blockhost.io` but `CloudClient` fallback is `https://trivia.ryzn.pro` (`Tiaga/blockhost_cli/cloud/config.py:get_default_api_url`, `cloud/client.py:CloudClient.__init__`)—a material config mismatch. | **Major.** |
| Compliance/trust/abuse | Vercel lists SOC 2 Type II and ISO 27001 controls ([Security & Compliance](https://vercel.com/docs/security/compliance)); edge DDoS protections and support are plan/service-specific. | **UNVERIFIED / PARTIAL.** Code has admin abuse records and user/node controls, but no independent compliance attestation, published status/SLA, DDoS service proof, security response policy, or complete AUP/abuse operations evidence was audited. `deploy/docker-compose.ha.yml` is operational guidance, not evidence of a running HA deployment. | **Blocker** for enterprise/security-sensitive buyers; **major** for public internet hosting. |

## 2. Fault tolerance and chaos test result

### Test boundary and observed services

I did **not** kill/restart services. The permitted read-only inspection showed a live deployment container (`blockhost-deploy-…`, port `127.0.0.1:32768`), the Postgres migration test service on port 5433, and `trivia-egress-proxy`; it did not show an isolated full BlockHost API/worker/node-agent/Caddy stack. Stopping or restarting these could interrupt a real app, a test service another workflow may be using, or Studio’s sandbox network. Therefore all requested chaos operations are **NOT RUN**. No conclusions below are presented as observed failure-test results.

The default production topology (`deploy/docker-compose.prod.yml`) has Postgres, Redis, one API service (default two Uvicorn processes inside that container), one worker service, and one Caddy. Only Caddy publishes 80/443. API/worker wait on Postgres/Redis health and a one-shot migration. Nodes run separately and are managed via `api/nodes.py`; the default compose does not run a node agent. `deploy/docker-compose.ha.yml` adds PgBouncer, durable Redis, a single beat scheduler and a nightly S3 dump, but explicitly leaves Postgres replica/failover manual.

| Failure scenario | Grade | Evidence-based expectation (inference unless noted) |
|---|---|---|
| Control-plane API container dies | **OUTAGE / DEGRADED** | One API service in default compose. Existing app containers may keep serving through Caddy only while routing/config remains available; deploy/control-plane operations fail. No API HA test. |
| Postgres stops/restarts | **DEGRADED / OUTAGE** | Database is the source of deployment/user/node/billing state. Compose restart policy and health checks help process recovery, but one primary is configured; no automatic failover. API/worker can fail requests during interruption. **Not tested.** |
| Redis stops/restarts | **DEGRADED** | Redis is cache/lock and task broker by HA-overlay comments. Default has AOF disabled, 64 MB/allkeys-LRU; queued work can be lost if Redis is broker in the active config. Rate limiting falls back locally (`services/rate_limit.py`), so limits differ per API process. **Not tested.** |
| Worker process/container dies during deploy | **DEGRADED / DATA-LOSS-RISK** | A single worker service is in default compose; job retry/recovery semantics depend on queue and task code. No observed restart/ack recovery test. Redis queue durability is off by default. **Not tested.** |
| Worker node dies mid-build | **DEGRADED** | Deployment status/build records are in control plane; node heartbeats and retries exist. Reassignment/retry of an in-progress build was not proven. Temporary image/source/build artifacts may be lost with that node. **Not tested.** |
| Node dies while apps run | **OUTAGE / DATA-LOSS-RISK** | Containers and local volumes reside on the node. Node evacuation/admin migration code exists, but no automatic, tested evacuation path/RPO is established here. Local-only app volume data is at risk if node disk is lost. **Not tested.** |
| Node agent loses WebSocket to control plane | **DEGRADED** | Node control channel is in `api/nodes.py` WebSocket route plus agent connection code; heartbeat/connection recovery behavior was not exercised. Running containers likely continue, but desired-state reconciliation and logs/commands may not. **Not tested.** |
| API restarts during deploy | **DEGRADED / UNVERIFIED** | DB state can persist, but no end-to-end crash/retry proof for interrupted dispatch or a halfway state transition. **Not tested.** |
| Disk fills up | **DATA-LOSS-RISK / OUTAGE** | Source uploads/build contexts, local deployment volumes and database volumes consume disk. No disk-full chaos test, enforced per-tenant disk quota proof, or operational alert was demonstrated. |
| Build hangs | **DEGRADED / DATA-LOSS-RISK** | Build runs on node agent. A universal hard timeout/resource cap and cleanup after timeout were not proven in this audit. |
| Docker daemon crashes | **OUTAGE / DEGRADED** | App containers on that host stop or become uncontrollable; automatic Docker restart/reconciliation was not proven. |
| Two deployments race for one app | **DATA-LOSS-RISK / UNVERIFIED** | API creates revisions and mutates deployment state; no concurrency/serialization test was run for same deployment. A race may make latest revision/state disagree with runtime image. |
| Caddy/ingress process or host dies | **OUTAGE** | Single Caddy service exposes 80/443 in default compose. Existing app containers can remain up but traffic has no configured second ingress. **Not tested.** |
| Paddle or platform billing webhook unavailable | **DEGRADED / MONEY-LOSS-RISK** | Webhook has signature and duplicate-event protection, but retry/reconciliation and provider outage recovery were not exercised. Do not assume Paddle retries alone guarantee local state convergence. |

**Evacuation, AutoHealer, auto-sleep/wake, backup restore, RPO/RTO:** Code exists for node evacuation, a background auto-sleeper, wake proxy, app/database snapshots, and restore routes (`api/admin.py`, `services/auto_sleeper.py`, `api/wake_proxy.py`, `api/backups.py`, `api/databases_backups.py`). No live restore/evacuation drill was run; operational correctness, cross-node recovery, backup integrity and achieved RPO/RTO are **UNVERIFIED**. Reasonable planning assumption—not measured: RPO is the time since last successful off-node backup and can be the entire interval or worse; RTO is manual-to-hours until a human restores/migrates and DNS/ingress converges. Do not publish an SLA until drills establish numbers.

## 3. Security and multi-tenant isolation

### Top 10 ranked risks/design gaps

1. **Critical — hostile build execution shares a Docker host.** User code and potentially user Dockerfiles execute during build (`src/blockhost_agent/agent.py:build_github_deployment`, `build_uploaded_deployment`). Runtime containers set memory/CPU, `no-new-privileges`, and drop capabilities (`runtime/docker_runtime.py`), but that does not prove the build has a VM boundary or prevent kernel/Docker escape. Separate disposable builders/VMs are required before inviting arbitrary public workloads.
2. **Critical — node Docker-daemon authority is a host-level trust boundary.** Agent runtime creates containers using the Docker runtime (`runtime/docker_runtime.py`); access to Docker daemon is effectively host administration. Exact production agent socket permissions/mounts and node firewall rules are **UNVERIFIED**. Compromised agent credentials/process can impact every tenant on that node.
3. **High — archive and volume boundaries deserve focused review.** Bedrock restore validates absolute/traversal paths and rejects links before extraction (`orchestrator/backup.py:_validate_archive_members`, `_extract_safely`). The game-server agent uses a custom tar filter that blocks traversal but permits links (`blockhost_agent/agent.py:_tar_extract_filter`); evacuation restore also extracts archives. These controls are better than an unguarded extraction, but crafted link/path cases and cross-tenant volume access still need isolated tests. Do not treat source inspection alone as proof of safety.
4. **High — no demonstrated network isolation between customer containers.** Runtime uses Docker bridge (`runtime/docker_runtime.py`) and resource limits; per-tenant egress/ingress policy, metadata-service blocking, inter-container isolation and abuse throttling were not established.
5. **High — billing/credit dual ledgers have unclear units.** `User.blockcoin_balance` and `ai_credits_balance` coexist. `api/credits_internal.py` spends `blockcoin_balance` for flat VPS credits, while `meter_prompt` charges `ai_credits_balance`; `api/credits.py` exposes both. Tiaga’s `CloudClient.get_balance` documents 1 credit=$1.00, while backend balance output computes USD value using cents-style credit interpretation. Reconcile before monetizing.
6. **High — PaaS teams are advertised without an evident authorization model.** User-owned deployments and no org boundary means adding shared access risks insecure ad hoc authorization; Pro `teams: true` is currently misleading until implemented.
7. **High — rate limiting degrades to process-local.** `services/rate_limit.py` uses Redis when reachable but falls back to a local dictionary/deque. With two API workers, an attacker can multiply the effective limit; restarts reset fallback counters. Check signup, login, password verification and expensive endpoints under Redis outage.
8. **Medium-high — password reset and MFA are not evidenced.** `api/auth.py` has signup, verification, login, refresh, logout, Google, and PAT endpoints. No password-reset/forgot-password route or customer TOTP/WebAuthn MFA route was found by route scan. This increases lockout/support and account-takeover exposure. Reconfirm across deployed version.
9. **Medium-high — PATs have no fine-grained scopes.** `create_pat` stores name, hash, prefix and optional expiry and describes use as Bearer; no permission scope was present in `PATCreateRequest`/model. A leaked CLI token therefore appears to have broad account authority. Short expiry/revocation help but do not replace scopes.
10. **Medium — upload/webhook and domain boundary require focused abuse testing.** GitHub webhook allows token or HMAC signature path; signature validation exists, but branch/repo binding, replay, public webhook rate limits and event dedupe need validation. Source is uploaded and staged centrally (`api/deployments.py:upload_deployment_source`). Studio path resolver `_safe_resolve_path` has an explicit containment check, but no SSRF/path traversal penetration test was performed. Domain DNS verification and Caddy registration need rebinding/takeover tests.

**Positive controls observed:** refresh rotation and logout-all exist in `api/auth.py`; PAT raw values are returned once and SHA-256 hash stored; Paddle signature comparison is timestamp-bounded and constant-time; source-path containment helper exists in Studio; BlockHost restore validates archive paths and links; runtime container resource caps and capability drop exist. These are code-level controls, not an independent security assurance.

**Abuse and operations:** Admin abuse-record routes exist in the standalone VPS control plane (`vps_control/api/admin.py`), but public AUP workflow, report intake, response-time targets, miner/phishing detection, egress controls and account suspension runbook were not verified. Treat this as missing until a staffed process and controls exist.

## 4. Billing and authentication flow

| Step | Status | Evidence / gap |
|---|---|---|
| Signup | **PARTIAL** | `api/auth.py:signup` creates account pending email verification. Rate limiting protects only as configured; no abuse signup proof. |
| Email verification | **WORKING in code / UNVERIFIED in production** | OTP verification and resend routes exist. SMTP delivery/configuration and expiry/rate policy in deployed env were not checked. |
| OAuth | **PARTIAL** | Google OAuth route exists. Provider configuration, account-linking edge cases and production callback settings are **UNVERIFIED**. |
| Password reset | **MISSING in reviewed routes** | No reset/forgot-password route found in `api/auth.py` route scan. User recovery is therefore unclear for password-only accounts. |
| Login brute-force protection | **PARTIAL** | Shared Redis rate limit falls back to process-local buckets (`services/rate_limit.py`). No MFA/lockout evidence. |
| Token expiry/refresh/revocation | **PARTIAL** | Refresh route rotates tokens; logout/logout-all exist. Access-token lifetime, compromised-token invalidation semantics and client storage security need production verification. |
| PAT | **PARTIAL** | One-time raw display/hash-at-rest/expiry/revoke. Fine-grained scopes not found. |
| Plan selection | **PARTIAL** | Hobby/Pro/Enterprise plan definitions exist in `services/platform_billing.py`. Plan seeding/configuration and live Paddle price mapping **UNVERIFIED**. |
| Checkout/payment | **PARTIAL** | Paddle checkout route exists for platform billing; separate resource and VPS billing paths remain. Live credentials, price IDs, tax/invoice settings and successful production checkout are **UNVERIFIED**. |
| Entitlement | **PARTIAL** | Entitlement checks are implemented for app counts, RAM/CPU/storage/domains and databases, but Pro `teams` is advertised without a corresponding team model. Cross-route enforcement consistency is **UNVERIFIED**. |
| Usage metering | **PARTIAL** | `meter_deployment` samples reserved RAM-hours and RX bytes. It does not meter CPU utilization, storage growth, outbound traffic, request count, LLM token costs or all provider charges. Sampling accuracy and missing intervals are untested. |
| Usage credit and overage | **MONEY-LOSS RISK** | Pro seed is $20/month, $20 usage credit, 2,000 compute GB-hours, 1,000 GB bandwidth and overages. `monthly_credit_usd` offsets accrued overage. Backend has a default $50 cap; zero means uncapped. What $1 of a Blockcoin/usage credit costs the company is not established. |
| Spend caps/alerts | **PARTIAL** | `services/platform_billing.py:enforce_spend_limits` provides threshold email/suspension. SMTP absent is a silent no-op; alert delivery and timing are not tested. Metering/suspension delay can permit overrun. |
| Payment failure/dunning | **MISSING / UNVERIFIED** | Subscription webhook handles created/updated/canceled states; no complete dunning, failed-payment recovery schedule or customer notification flow was established. Running-app behavior on past-due/unpaid status needs explicit validation. |
| Cancellation | **RISKY** | `api/platform_billing.py:cancel_platform_subscription` asks Paddle to cancel immediately and states user immediately falls back to Hobby. That can downgrade limits while apps are running; no documented grace period/data retention migration. Provider API failure behavior must be reviewed. |
| Refund | **MISSING / UNVERIFIED** | No end-user refund workflow or policy-driven refund endpoint was evidenced. Paddle admin capability is not a product refund process. |
| Tax/invoices | **UNVERIFIED** | Provider checkout may offer facilities; no production tax configuration, invoice rendering, jurisdiction coverage or reconciliation was audited. Do not claim tax compliance based on using Paddle. |
| Webhook idempotency | **PARTIAL** | Paddle webhook verifies HMAC/timestamp and uses processed event records (`api/billing.py:paddle_webhook`). Credit spending has idempotency keys. Concurrent duplicate delivery, transaction crash/retry, out-of-order events and reconciliation were not tested. |
| Double spend / ledger | **PARTIAL** | Credit spend uses row lock + unique processed-spend key. However separate `blockcoin_balance` and `ai_credits_balance` wallets and multiple products complicate a single ledger; no independent concurrent spend test in this audit. |
| Data deletion/archive | **UNVERIFIED** | Account deletion/export/retention and paid cancellation data lifecycle were not traced. |

### Money-sensitive findings first

- **Credit units are inconsistent across the system.** Tiaga says “1 credit = $1.00 USD” (`Tiaga/blockhost_cli/cloud/client.py:get_balance`). Backend returns a balance and `usd_value` computed from integer balance in `api/credits.py`; Studio and VPS also use credit counts and credit packs. The backend internal VPS charge uses `1499` for the starter SKU, apparently cents-style, while CLI text claims dollars-per-credit. This may be a stale doc, but customers and AI charge limits cannot safely rely on guesswork.
- **The $20 plan plus $20 usage credit is not itself a margin model.** Metered overage is a customer price, not provider cost. Hardware, storage, backups, outbound bandwidth, payment fees, support, failed nodes and AI inference costs must be accounted for separately.
- **Cancellation takes effect immediately in local plan resolution.** Pro workloads can exceed Hobby limits at that moment; the system needs explicit grace/stop/data-retention behavior to prevent surprise downtime/data loss.
- **VPS has a separate billing boundary.** `blockhost-vps` calls BlockHost internal credit endpoints and also has Paddle checkout/webhook logic. Its order/provision workflow has tests with mocked Contabo, not evidence of provider production reliability or recurring monthly collection.

## 5. Ecosystem review

### Tiaga CLI (`bh`)

Raw `--help` output is in the appendix. Commands are `chat`, `demo`, `deploy`, `dev`, `env`, `link`, `login`, `logout`, `logs`, `projects`, `pull`, `push`, `resume`, `unlink`, `up`, and `whoami`.

| Vercel CLI surface | Tiaga status |
|---|---|
| Deploy / local dev / project linking / env / logs / project list | Present as CLI commands; cloud end-to-end reliability **UNVERIFIED**. |
| Domains / DNS status | No command listed; **missing**. |
| Rollback / instant promote | No command listed; backend rollback exists but deploys a revision again. |
| Inspect deployment / deployment history | No explicit inspect command; `projects` and `logs` exist. |
| Alias / production target | No alias/promote command listed. |
| Teams / org switching | **Missing**. |
| Git provider linking/preview | `deploy` exists; first-party provider setup and PR previews **missing/unverified**. |
| Offline behavior | Local `dev` and chat/UI paths exist, but exact offline behavior and authentication cache are **UNVERIFIED**. |
| Install experience | **UNVERIFIED** from actual clean-machine install. |

Important implementation issue: `Tiaga/blockhost_cli/cloud/config.py` defaults to `https://blockhost.io`; `cloud/client.py:CloudClient.__init__` hardcodes fallback `https://trivia.ryzn.pro`. A user constructing the client without saved config/env may reach different service than a user using the config helper. Normalize this before release. The CLI’s current `--help` also calls it Blockhost but may not reflect deploy backend feature parity.

### BlockHost Studio

Observed end-to-end structure: user prompt enters `api/chat.py:chat` and the agent graph/tools; project file changes are confined through project workspace helpers, preview is exposed through `api/preview.py`, project snapshots/version rollback are in `api/projects.py`, and `deploy_to_blockhost` packages/uploads source and calls BlockHost deployment APIs. This is a genuine product flow, not merely a landing-page concept. Production credentials, configured auth issuer/JWT algorithm, and a successful real deploy were **UNVERIFIED** in this audit.

Security/cost limits: sandbox launch in `sandbox/manager.py` applies memory/swap bounds and `no-new-privileges`; code can install packages and run user project processes. A shared Docker daemon and outbound egress proxy still make the sandbox a high-value boundary. The agent graph has bounded iteration/timeout settings, but model/provider failure behavior, maximum spend per request, token accounting completeness and denial-of-service resistance require production tests. Studio credits include managed-LLM metering and BYOK; pending spend retries exist. There are separate `ai_credits_balance` and Blockcoin amounts in BlockHost, so UX must clearly label which balance pays for hosting vs AI.

V0/Lovable/Bolt comparison: they compete on polished browser-first prompt-to-app generation and rapid preview/share loops. Studio has the core prompt/workspace/preview/deploy shape, but relative quality, model selection, frontend polish, collaboration, reliability, provider integrations and real usage cost are **UNVERIFIED** without a hands-on benchmark. Do not claim parity from endpoint presence.

### Managed VPS

`blockhost-vps` is a separate FastAPI/control-plane codebase. Its `vps_control/api/instances.py` creates orders; `provisioning.py` and `workers.py` poll provider state/bootstrap; `vps_control/contabo.py` is the provider integration; activation charges credits through BlockHost internal `spend-flat`. The checked-in tests mock Contabo. The requested Hetzner provider is **MISSING** in the reviewed provider implementation. Catalog SKU/provider availability and actual provider invoice costs are **UNVERIFIED**.

The current test fixture/order evidence shows starter activation charges `1499` credits with idempotency key `vps:{instance.id}:activate`. This proves a one-time activation charge in the tested path, not recurring monthly revenue collection or provider-cost recovery. `workers.py` has a nonpayment polling path, but recurring invoice timing and real customer lifecycle were not run. Onboarding time, actual failure compensation, IP reassignment, backups, provider dispute path and support coverage are **UNVERIFIED**. A provisioning API success is not equivalent to customer-ready VPS with safe firewall, recovery, abuse response and recurring billing.

## 6. Business reality

### Cost model: transparent sensitivity, not invented provider quotes

**No reliable bill of materials exists in the audited source.** Current host/node prices, allocatable RAM after system overhead, region/bandwidth pricing, storage/backup costs, card fees, customer concurrency, AI prompt distribution and actual provider invoices were not available. Therefore an actual dollar cost per user or gross margin is **UNVERIFIED**. The arithmetic below is a sensitivity model, not a vendor quote or forecast.

Platform seed assumptions (`services/platform_billing.py`): Hobby $0, 150 compute GB-hours + 50 GB bandwidth included; Pro $20/mo, $20 monthly usage credit, 2,000 compute GB-hours + 1,000 GB bandwidth included. Seed pricing lists $0.0125 per compute GB-hour and $0.15/GB bandwidth overage after included units. It does not establish hardware cost.

Illustrative compute-only model: assume a worker has **12 GB allocatable RAM** and costs **$40/month** (both explicitly hypothetical), 730 hours/month, perfect bin packing, no CPU saturation and no redundancy. Number of workers is `ceil(users × used RAM-GB-hours / (730 × 12))`.

| Cohort and load assumption | Average active reserved RAM | Approx. worker count | Hypothetical worker cost | Cost/user before all excluded costs |
|---|---:|---:|---:|---:|
| 100 Hobby users each use all 150 GB-hours | 20.5 GB | 2 | $80/mo | $0.80/mo |
| 1,000 Hobby users each use all 150 GB-hours | 205.5 GB | 18 | $720/mo | $0.72/mo |
| 100 Pro users each use all 2,000 GB-hours | 274.0 GB | 23 | $920/mo | $9.20/mo |

These averages conceal peak concurrency: Hobby can reserve up to 1 GB per app and Pro 4 GB per app, with multiple apps per customer and Pro apps do not auto-sleep. Peak capacity, CPU, database nodes, persistent disk, egress, backup copies, control plane, monitoring, support, payment cost and redundancy are excluded. A single-node loss requires spare capacity if workloads are to recover. The $40 worker assumption is not a BlockHost supplier price. Bandwidth cost cannot be calculated without provider egress pricing and measured traffic. AI cost cannot be calculated without tokens/model mix and an inference invoice; managed model cost must be deducted from AI credit receipts.

**Critical pricing question:** Pro takes $20 and includes $20 of metered usage credit. If “credit” is a dollar-for-dollar customer usage liability, then subscription revenue is fully offset before payment fees and fixed platform cost. Margin exists only if utilization is low, unused credit expires, the credit buys at a markup over actual provider cost, or there is separate recurring/overage revenue. Define the exact product contract and cost ledger; do not advertise this offer until a cohort stress test shows positive contribution margin.

VPS break-even cannot be responsibly estimated from SKU price alone: obtain provider invoices by region/SKU, bandwidth/IPv4/backups, Paddle fees/tax/refund rate, support time and expected idle capacity. A 1499-credit charge must be mapped to USD and billing period before comparing to monthly supplier cost.

### Honest positioning

**Where BlockHost could win:** long-running Docker apps; a single account for managed app hosting, VPS and an AI coding tool; transparent caps/credits after their unit is fixed; direct customer-owned VPS workflows; potentially regional focus and support tailored to South Asian indie developers. These are product hypotheses, not demonstrated market advantages.

**Where it cannot credibly match Vercel near term:** global edge/POP density, Git-based PR preview polish, ecosystem/integrations, mature framework/build cache, enterprise access control, compliance evidence, proven incident response, support scale, and operational history. Vercel currently advertises Hobby free and Pro at $20/month with included usage credits and plan-dependent collaboration/usage; verify current terms on [its pricing page](https://vercel.com/pricing) before any comparison or pricing copy.

**Realistic first customer:** an indie developer or tiny agency in South Asia who already understands Docker/VPS, wants a small API/web app plus persistent process and optional VPS, and accepts a beta with transparent limits. Avoid regulated customers, large teams, critical workloads and users expecting global edge or 24/7 enterprise SLA.

**Smallest paid product:** one paid app-hosting tier with account recovery, one well-supported source-to-deploy path, custom domain + verified TLS, environment secrets, logs, tested rollback, explicit usage and spend cap, Paddle receipt/refund support, abuse controls and a tested off-node backup/restore. Keep VPS as separately priced, supplier-costed SKU. Studio AI should be BYOK or tightly capped until per-session inference economics are known.

## 7. Prioritized roadmap

Effort: S = days, M = 1–3 weeks, L = more than 3 weeks; estimates assume one experienced engineer and exclude provider approval/operations.

### Must fix before any paying customer

| Item | Effort | Dependencies |
|---|---:|---|
| Unify credit units, wallets, ledger entries, idempotency and customer-facing balance labels; migrate old balances safely. | L | Product decision on USD/credit; audit all BlockHost, Studio, Tiaga and VPS charges. |
| Prove real payment lifecycle: checkout, webhook replay/out-of-order, failed payment, cancellation/grace, refund, invoice/tax responsibility and reconciliation. | L | Paddle sandbox + production account config; accounting/legal decisions. |
| Add password reset and recovery; document access/refresh expiry and enforce MFA for admins; scope PATs. | M | Auth email deliverability; token model/API client changes. |
| Isolate hostile builds from node host (disposable VM/build workers) and verify runtime network/volume/Docker boundaries. | L | Infrastructure budget, build queue redesign, threat model. |
| Run destructive chaos only on a disposable stack; drill Postgres/Redis/API/worker/node loss and backups/restores; record RPO/RTO and remediate. | M | Isolated compose/VM fixture, synthetic tenants and nonproduction provider. |
| Fix CLI API URL mismatch and verify default environment/installation on a clean machine. | S | Pick canonical production hostname. |
| Remove/implement Pro “Team collaboration”; ship only entitlements that are enforced. | M | PaaS organization and membership/RBAC schema if retained. |
| Add customer-visible terms, AUP, abuse intake, privacy/data deletion/retention, support hours and truthful beta/SLA status. | M | Operator coverage, business/legal review. |

### Needed for a public beta

| Item | Effort | Dependencies |
|---|---:|---|
| GitHub App install, repository/branch selection, commit statuses, PR previews, preview cleanup and monorepo root support. | L | Auth/org model, preview URL/domain lifecycle, isolated build capacity. |
| Rework deployment rollback into an atomic route/image switch and add tested promote/rollback API + CLI. | M | Immutable artifacts, Caddy traffic switch and health gates. |
| Add durable queue configuration and retry/dead-letter/reconciliation; Redis HA settings in actual deployed compose, not only overlay. | M | Queue semantics/idempotent tasks, monitoring. |
| Add node capacity/health alerts, disk quotas/alerts, per-tenant storage accounting and failed-node recovery automation. | L | Node telemetry and spare capacity/provider API. |
| Verify TLS issuance/renewal, apex/www redirects, wildcard policy and domain takeover protections in a staging DNS zone. | M | DNS provider behavior, ingress lifecycle. |
| Publish logs/metrics retention, app health alerts, incident/status page and support response policy. | M | Operations staffing and monitoring backend. |
| Make paid tier cost model positive under load; publish hard caps and bill previews, test suspend/resume around spend caps. | M | Real cloud bills, load profiles and ledger correction. |
| Make VPS recurring billing/customer lifecycle explicit; verify Contabo SKU/cost by region, provisioning timeout compensation and backups. | M | Provider credentials, actual invoice and customer support playbook. |

### Later

| Item | Effort | Dependencies |
|---|---:|---|
| Multi-region placement, global CDN/cache and image optimization. | L | Demand, traffic engineering, edge vendor/capital. |
| PaaS organizations, role templates, invitations, SSO/SAML and audit export. | L | Team product validation and secure authorization model. |
| Managed KV/blob product, connection pooling, point-in-time DB recovery and self-service restores. | L | Storage architecture, backup restore drills and support model. |
| Terraform/provider SDK and richer CLI (domains, inspect, teams, env targets, promotion). | M/L | Stable public API and versioning policy. |
| Compliance certifications and enterprise SLAs. | L | Security program, audit scope, monitoring/incident maturity and budget. |

### Recommended first paid launch / cut list

Ship only: individual accounts, one source-upload or GitHub deploy path, Docker web/API apps in one stated region, basic logs, environment secrets, custom domains with verified TLS, one small managed database option if its backup/restore is drilled, explicit included usage and hard spend cap, tested support/refund flow, and a clearly labelled beta.

Cut for that launch: “Vercel alternative/parity” claims; global edge/regions; Pro team collaboration; Enterprise/SAML/99.99% SLA; unlimited/uncapped billing; unverified auto-healing/evacuation claims; untested database restore guarantees; broad framework support claims; general-purpose untrusted Docker builds on shared hosts; bundling uncapped AI; and VPS recurring-price claims until provider cost and collection are demonstrated.

## Appendix A: raw command outputs

Commands below were run for this audit. Outputs are preserved as received, except long IDs in the Docker table are shown as printed.

### Repository state

Command: `git status --short --branch`

```text
## feature/production-ready...origin/feature/production-ready [ahead 2]
 M BUYER_README.md
 M Dockerfile.pro-release
 M LICENSE-COMMERCIAL.md
 M LICENSE-PERSONAL.md
 M LICENSE-RESELLER.md
 M PRIVACY.md
 M PRODUCT_DESCRIPTION.md
 M README.md
 M REFUND_AND_SUPPORT.md
 M docker-compose.pro.yml
 M docs/EDITION_AUDIT.md
 D docs/LEMON_SQUEEZY_SETUP.md
 M docs/PRICING_AND_UPDATES.md
 D scripts/build_lemon_release.py
 M scripts/compile_core.py
 D scripts/smoke_test_buyer_flow.sh
 M src/blockhost_agent/agent.py
 M src/blockhost_backend/api/admin.py
 M src/blockhost_backend/api/auth.py
 D src/blockhost_backend/api/lemon_webhook.py
 M src/blockhost_backend/api/nodes.py
 M src/blockhost_backend/api/servers.py
 M src/blockhost_backend/edition.py
 M src/blockhost_backend/main.py
 M src/blockhost_backend/orchestrator/resources.py
 D src/blockhost_backend/release_config.json
 M src/blockhost_backend/services/auto_sleeper.py
 M src/blockhost_backend/services/background_workers.py
 D src/blockhost_backend/services/license_guard.py
 M src/blockhost_backend/services/startup.py
 M start.ps1
 M start.sh
 M tests/test_editions.py
 D tests/test_license_guard.py
?? scripts/build_release.py
```

The changes above predate this audit turn. This audit added only this document.

### Tiaga CLI help

Command: `cd /home/seems/Tiaga && .venv/bin/python -m blockhost_cli.main --help`

```text
Usage: python -m blockhost_cli.main [OPTIONS] COMMAND [ARGS]...

  Blockhost — AI coding assistant and Cloud Platform CLI.

Options:
  -c, --cwd DIRECTORY
  -r, --resume                  Interactively select and resume a past session
  --tui [auto|textual|minimal]  Interface mode: textual TUI (default on a TTY)
                                or plain minimal output
  --version                     Show the version and exit.
  --help                        Show this message and exit.

Commands:
  chat      Chat with the Blockhost AI assistant or execute a single prompt.
  demo      Launch the interactive Textual TUI demo.
  deploy    Deploy current project to Blockhost Cloud PaaS with Caddy...
  dev       Run local dev server with auto-reload and collision detection.
  env       Manage environment variables for Blockhost Cloud projects.
  link      Link current directory to a Blockhost Cloud project.
  login     Authenticate with your Blockhost account.
  logout    Sign out of your Blockhost account.
  logs      View runtime logs of a Blockhost cloud project.
  projects  List all your projects on Blockhost Cloud.
  pull      Pull project files from Blockhost Studio into the local...
  push      Push code, environment variables, or configuration to...
  resume    Resume a previous session with interactive fuzzy selector.
  unlink    Unlink current directory from its Blockhost project.
  up        Deploy current project to Blockhost Cloud PaaS with Caddy...
  whoami    Display currently authenticated user and active cloud...
```

### Docker runtime inventory (read only)

Command: `docker ps -a`

```text
CONTAINER ID   IMAGE                                                  COMMAND                  CREATED        STATUS                      PORTS                                         NAMES
dbb03f499fce   blockhost-build-d0386753-945e-4cdf-8605-9cd382e97f36   "python3 -m http.ser…"   18 hours ago   Up 5 hours                  127.0.0.1:32768->8000/tcp                     blockhost-deploy-d0386753-945e-4cdf-8605-9cd382e97f36-c5e12070
b447321e70ad   postgres:16-alpine                                     "docker-entrypoint.s…"   19 hours ago   Up 4 hours                  0.0.0.0:5433->5432/tcp, [::]:5433->5432/tcp   test-postgres-migration
24fbd6603a67   8f7a03b0f1f2                                           "sh -c 'npm run buil…"   3 days ago     Exited (1) 3 days ago                                                     priceless_mirzakhani
31ea917a6f24   8f7a03b0f1f2                                           "sh -c 'npm run buil…"   4 days ago     Exited (1) 4 days ago                                                     upbeat_chandrasekhar
d280755b2e28   trivia-egress-proxy:latest                             "/squid-entrypoint.sh"   7 days ago    Up 5 hours                   3128/tcp                                      trivia-egress-proxy
a638337e4d42   redis:7-alpine                                         "docker-entrypoint.s…"   13 days ago    Exited (255) 39 hours ago    127.0.0.1:6379->6379/tcp                      blockhost-local-redis
73cc542ce1a8   postgres:16-alpine                                     "docker-entrypoint.s…"   13 days ago    Exited (255) 39 hours ago    127.0.0.1:5432->5432/tcp                      blockhost-local-postgres
```

Other commands: `docker compose ps` from repository root returned `no configuration file provided: not found` (production compose is under `deploy/`). Plain sandbox `docker ps` returned a permission-denied error opening `/var/run/docker.sock`; the read-only inventory above was run after explicit permission. **Chaos commands run: none.**

### Source searches / inspection commands

Representative read-only commands used (output was inspected; their full broad `rg` output is intentionally not duplicated):

```text
rg -n "@router\.(get|post|put|patch|delete)|def (spend_credits|check_spend_cap|cancel|create_token|refresh|verify)|blockcoin_balance|ai_credits_balance|idempotency_key|subscription\." src/blockhost_backend/api src/blockhost_backend/services src/blockhost_backend/database/schema.py
sed -n '1,240p' src/blockhost_backend/services/platform_billing.py
sed -n '1,180p' deploy/docker-compose.prod.yml
sed -n '1,200p' deploy/docker-compose.ha.yml
sed -n '1,180p' src/blockhost_backend/services/rate_limit.py
rg -n "def (extract|unpack|deploy|_safe_resolve_path|run_agent|run_chat|create_project)|extractall|TarFile|DockerClient|docker.sock|mem_limit|nano_cpus|network_mode|cap_drop|read_only|no-new-privileges|async def (deploy|chat)|@.*(post|websocket)|password/reset|forgot-password|reset-password|password-reset|two.factor|totp|saml|audit" src/blockhost_agent src/blockhost_backend /home/seems/trivia/blockhost-studio/backend/trivia /home/seems/blockhost-vps/vps_control
```

### Vercel sources consulted

- [Pricing and plan features](https://vercel.com/pricing)
- [Git integrations](https://vercel.com/docs/git) and [Vercel for GitHub](https://vercel.com/docs/git/vercel-for-github)
- [Custom domains](https://vercel.com/docs/domains/set-up-custom-domain)
- [Environment variables](https://vercel.com/docs/environment-variables)
- [Function limits](https://vercel.com/docs/functions/limitations) and [runtimes](https://vercel.com/docs/functions/runtimes)
- [Cron jobs](https://vercel.com/docs/cron-jobs/usage-and-pricing)
- [Observability](https://vercel.com/docs/observability) and [runtime logs](https://vercel.com/docs/logs/runtime)
- [Storage](https://vercel.com/docs/storage), [Marketplace storage](https://vercel.com/docs/marketplace-storage), and [Blob](https://vercel.com/docs/vercel-blob)
- [Rollback](https://vercel.com/docs/deployments/rollback-production-deployment) and [rolling releases](https://vercel.com/docs/rolling-releases)
- [SAML](https://vercel.com/docs/saml) and [security/compliance](https://vercel.com/docs/security/compliance)

## Conclusions I am least sure about

1. **Which hostname and JWT issuer/algorithm are live in production.** Repo defaults conflict; verify the deployed env, DNS, Studio config and VPS JWKS consumer against the running service.
2. **Whether deployed app workloads are actually single-region.** The checked-in default topology shows one Caddy and no edge tier, but production node inventory/regions were unavailable. Verify DNS, node locations and traffic routing.
3. **Whether recurring VPS billing and recovery are complete.** Mocked tests exercise initial Contabo provisioning and activation charge, not production Paddle collection, failed renewals, or supplier invoices. Run a sandbox subscription lifecycle and reconcile provider costs.
4. **Whether backup archives are safely constrained.** Code has generic tar extraction sites; determine exact archive provenance, Python version/filter behavior and path handling, then fuzz crafted archives in an isolated fixture.
5. **Whether plan limits and billing entitlements match the public UI.** Seed data says $20 Pro with $20 credit and teams; inspect live DB seed/migration, frontend copy, Paddle price and production enforcement before quoting customers.
6. **Real cost per user and AI session.** Requires actual cloud/provider invoices, allocation and concurrency telemetry, bandwidth, backups, payment fees and model invoices. Run a representative load test and reconcile at least one month of usage.

Until those checks are complete, BlockHost is best described as a promising multi-product beta with a working codebase and significant operational/product gaps—not a Vercel-equivalent production platform.
