# Private node networking and VPS migration

## WireGuard rollout settings

Core stores a node's `wireguard_address` and `wireguard_public_key` when the node registers. Set both `WIREGUARD_ADDRESS` and `WIREGUARD_PUBLIC_KEY` in the node's `/etc/blockhost/agent.env`, then restart the agent so it registers the identity. The WireGuard interface and peer configuration must already be installed on the node and ingress host.

On each agent, set `AGENT_BIND_IP` to that node's WireGuard interface address. The agent control listener and published app ports bind to this address. The setup scripts default the listener to loopback; pass `--agent-bind-ip <wg-address>` to `scripts/setup-agent-node.sh` after provisioning the interface.

Once every Core API worker, ingress proxy, and eligible node can reach the overlay, set `REQUIRE_PRIVATE_NODE_INGRESS=true` on Core and the agent. Core then refuses agent calls and app routes for nodes without a registered WireGuard address, and app port publication rejects public, loopback, or unspecified bind addresses. Keep this setting off until the overlay is verified on all nodes; keep public VPS orders disabled throughout this rollout. Caddy's HTTP and TLS endpoints remain public ingress, while node upstreams use the overlay.

The repository now records node peer identity and selects private node addresses, but it does not create WireGuard keys, install peer configs, or open firewall rules. Those are operator infrastructure steps and must be completed and connectivity-checked before enabling the strict setting.

## Legacy VPS import

After applying Core migrations, set `VPS_DATABASE_URL` to the legacy VPS service database URL and run:

```sh
./.venv/bin/python scripts/import_legacy_vps.py
```

The default is a dry run. Review the report for missing owner IDs, provider ID collisions, and differences in records already imported. Resolve identity mismatches before applying:

```sh
./.venv/bin/python scripts/import_legacy_vps.py --apply
```

The importer preserves instance UUIDs, owners, Contabo IDs, plan/region, addresses, SSH keys, status, billing references, and existing app deployment and event records. Existing Compose deployments remain references and are not converted to Core app containers. Bootstrap-secret ciphertext is re-encrypted at rest by Core and remains opaque. The importer does not move billing subscriptions or start/stop provider instances.

Core exposes owner-scoped list, status, event, and SSH-key update APIs for imported VPS records. The legacy `/api/agent/ws` heartbeat/event protocol is accepted by Core after the instance token hash is imported. This bridge does not yet translate legacy Compose control jobs, so keep the legacy VPS control service available for deployment actions until those operations move to Core. The SSH-key update requires a registered Core node agent and adds the supplied key to root's `authorized_keys`; customers continue to retain root control. New VPS orders remain closed. Core order creation and recurring billing are not enabled by this migration.

## Studio runtime

Published Studio apps use the `studio_web` runtime. They serve the Vite `dist` directory and load optional Node route modules from `server/routes/`. Each route module can export a default `GET` handler or named `get`, `post`, `put`, `patch`, and `delete` handlers; handlers receive `(req, res, db)`, where `db` is the app's `better-sqlite3` database at `/data/db.sqlite3`. Studio's bundler continues to exclude local SQLite files, so deploys start with an empty database and preserve the persistent `/data` volume on later publishes.
