# Blockhost HA / Scale Runbook

Target: multi-node, up to ~100k registered users. This documents the operational
side of `docker-compose.ha.yml` and the code-level changes (Celery queues,
per-node agent tokens, RS256, pgbouncer).

## 1. Daily topology

```
            ┌─ caddy (80/443) ── api:8000 xN (--scale api=N, Docker DNS RR)
            │                        │  pgbouncer:5432 ── postgres
            │                        ├─ redis (AOF, noeviction) = broker+cache+rate limits
Internet ──┤                   beat (1 instance — never scale)
            │                   worker xN (queues: provisioning / billing / maintenance)
            │
            └─ agent nodes (per-node AGENT_TOKEN, optionally WireGuard/TLS)
```

Bring-up:
```bash
docker compose -f docker-compose.prod.yml -f docker-compose.ha.yml up -d
docker compose -f docker-compose.prod.yml -f docker-compose.ha.yml up -d --scale api=4
```

Rules:
- `beat` is a singleton. Scaling it duplicates schedules (tasks are
  single-flight guarded, but don't rely on it).
- `migrate` uses the DIRECT postgres DSN (alembic + session advisory locks do
  not work through transaction pooling). api/worker/beat use pgbouncer.

## 2. Agent node fleet

- Register: Admin → pre-register node → you get a per-node token. Set it in
  `/etc/blockhost-agent.env` as `AGENT_TOKEN` (or write it to
  `/etc/blockhost/agent_token`, mode 0600). The control plane stores the
  Fernet-encrypted copy (`nodes.agent_token_encrypted`) and uses it for all
  control→agent calls. Rotate with `POST /api/nodes/{id}/rotate-token`.
- Transport: set `AGENT_SCHEME=https` + `AGENT_TLS_CA=/path/ca.pem` in the
  control plane `.env` once agents run with `AGENT_TLS_CERT`/`AGENT_TLS_KEY`.
  Recommended alternative: WireGuard mesh between control plane and agents;
  keep scheme http inside the tunnel.
- Legacy nodes without a stored token fall back to the shared
  `WORKER_AGENT_TOKEN` with a one-time warning — rotate them promptly.

## 3. Auth (RS256)

- Generate once: `openssl genrsa -out jwt_private.pem 2048 && openssl rsa -in jwt_private.pem -pubout -out jwt_public.pem`
- Set `JWT_PRIVATE_KEY` / `JWT_PUBLIC_KEY` / `JWT_KEY_ID` in Blockhost `.env`.
  Production validation REQUIRES the private key.
- JWKS is published at `https://<domain>/api/.well-known/jwks.json`.
  Studio verifies via `BLOCKHOST_JWKS_URL` (defaults to
  `<BLOCKHOST_AUTH_URL>/api/.well-known/jwks.json`) — the shared HS256 secret
  is then only a fallback for legacy tokens.
- HS256 remains accepted while `JWT_SECRET_KEY` is set (transition window);
  once every product verifies via JWKS, rotate the HS256 secret to a random
  value and treat it as dead.

## 4. Backups + restore drill (monthly)

- Nightly `pg_dump -Fc` lands in `s3://$S3_BACKUP_BUCKET_NAME/postgres/`.
- Restore drill:
  ```bash
  createdb -h <host> -U blockhost blockhost_restore
  pg_restore -h <host> -U blockhost -d blockhost_restore --no-owner blockhost-<ts>.dump
  psql -h <host> -U blockhost -d blockhost_restore -c "\dt" | wc -l   # expect full table list
  # then: run the API against it once with DATABASE_URL pointed at the copy
  ```
- A backup you haven't restored is a hope, not a backup. Drill monthly.

## 5. Dead-letter queue

- Failed Celery tasks (after 5 backoff retries) land in `failed_jobs`.
- Inspect: `SELECT task, failed_at, error FROM failed_jobs ORDER BY failed_at DESC LIMIT 20;`
- Requeue: `celery -A blockhost_backend.worker.celery_app call <task_name> --args '<json>'`
  after fixing the root cause, then delete the row.

## 6. Capacity math (100k registered / ~10% DAU)

- Studio sandboxes: 512MB cap, 15-min idle reap → 1,500 concurrent ≈ 750GB RAM
  ≈ 10–16 sandbox hosts (64GB). Studio backend + preview app scale to 2–4
  replicas; workspaces must eventually move to S3 bundles for cross-host
  scheduling (deferred).
- Blockhost servers: RAM is the binding constraint; Hobby scale-to-zero keeps
  the fleet honest. `select_best_node` picks the node with most free active RAM.
- Postgres: pgbouncer 500 client conns / 25 pool; watch `SHOW POOLS;` cl_waiting.
- Alert on: pgbouncer cl_waiting > 0 sustained, redis memory + rejected
  connections, failed_jobs new rows, settlement queue age, node heartbeat
  staleness, disk > 80% on any node.

## 7. Deferred (next passes)

- Patroni / streaming replica for automated Postgres failover.
- Cross-host sandbox scheduling (needs S3-backed workspaces).
- Native table partitioning for `usage_events` / `blockcoin_ledger` (UUID PKs
  block declarative partitioning; needs PK redesign first).
- Load-test execution (locust/k6 at 5–10x expected peak).
