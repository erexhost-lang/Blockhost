# Staging network and VPS acceptance gate

This is an operator runbook and release gate. No staging infrastructure is configured by this repository, and completion must be recorded with environment-specific evidence before opening orders.

## Current release state

- Keep `PUBLIC_VPS_ORDERS_ENABLED=false` in every deployment. Core's `/api/vps/orders` returns 403 while it is false; setting it true still returns 503 because order creation is not implemented. Do not treat either response as a launch-ready order flow.
- Keep `REQUIRE_PRIVATE_NODE_INGRESS` disabled until the overlay checks below pass on every eligible node and ingress/API worker. The database provisioning and ingress routes are not yet backed by an external TLS gateway.
- Keep PostgreSQL and Redis on private container networks. Do not add published host ports or expose direct connection URLs to customers.

## 1. WireGuard and ingress staging

Record the staging environment, commit/image, test time, node name, overlay address, and operator for each check.

1. Generate unique WireGuard key pairs for the ingress host and each eligible node. Store private keys in the deployment secret store and distribute only public keys. Allocate non-overlapping private addresses.
2. Configure the interface and peer on both sides, including endpoint/keepalive settings as required by the network. Persist interface configuration across reboot. Add narrowly scoped firewall rules for the WireGuard transport and overlay traffic; do not expose agent ports on the public interface.
3. Configure each agent's `WIREGUARD_ADDRESS`, `WIREGUARD_PUBLIC_KEY`, and `AGENT_BIND_IP` to its assigned identity/address, then restart it. Confirm Core records the address and public key and rejects duplicate addresses or invalid identities.
4. From each Core API worker and the ingress proxy, verify overlay reachability to every eligible agent. Verify the reverse path where the agent needs to call Core. Check the agent port and a real app upstream over the overlay.
5. From an external host, verify the agent port and app container ports are unreachable on the node's public address. Verify intended customer HTTP/HTTPS ingress still works through Caddy and reaches the app through its overlay address.
6. Reboot one staging node and the ingress host; confirm the tunnel and routes recover without manual intervention. Test a peer outage and confirm Core fails closed rather than falling back to a public node address when `REQUIRE_PRIVATE_NODE_INGRESS=true`.
7. Only after all checks pass, enable `REQUIRE_PRIVATE_NODE_INGRESS=true` consistently on Core and agents. Repeat ingress and agent checks after restart/rollout.

Acceptance evidence: redacted peer/interface configuration, firewall policy, reachability results from each participating host, external negative port scan, successful Caddy request, reboot recovery, and fail-closed result. Never put private keys in this evidence.

## 2. PostgreSQL and Redis TLS gateway

The gateway and endpoint allocator are not implemented. Keep this section blocked until an implementation is deployed to staging.

Required behavior and checks:

1. Allocate a unique external hostname and port (or equivalent unique endpoint) per database instance. Persist allocation ownership and prevent collisions under concurrent creation.
2. Terminate TLS at the gateway with verifiable certificates and route only to the matching private PostgreSQL or Redis service. Keep backend containers on private networks and do not publish their database ports on the host.
3. Return customer connection details only after the gateway route, certificate, and backend health are ready. Use `verify-full`/certificate validation for PostgreSQL clients and TLS plus certificate validation for Redis clients.
4. From an external staging client, connect successfully to each engine using its issued TLS endpoint and credentials. Verify database isolation and authentication failure for wrong credentials and wrong SNI/hostname.
5. From an external host, verify direct backend ports and unallocated gateway ports are unreachable. Confirm deleting an instance releases its endpoint and that a subsequent allocation cannot reach the deleted backend.
6. Exercise gateway restart, backend restart, and endpoint exhaustion. Confirm health/readiness behavior and that failed allocation does not publish a usable connection URL.

Acceptance evidence: allocator concurrency/collision results, certificate-chain and hostname verification, successful PostgreSQL and Redis TLS client sessions, unauthorized/direct-port negative checks, deletion/reuse check, and restart recovery.

## 3. Core VPS lifecycle prerequisites

Core order creation remains unavailable until each item is implemented and verified:

- recurring VPS billing and idempotent payment/refund handling, including webhook replay/order, renewal failure, cancellation, grace, suspension, and paid-through access;
- provider create/readiness/bootstrap lifecycle with bounded retries, idempotency, compensation, and operator-visible failure state;
- interrupted provisioning recovery and reconciliation against provider state;
- customer termination with authorization, provider deletion, billing stop/refund policy, and terminal audit record;
- legacy Compose control job compatibility or a completed migration of those deployments;
- measured supplier costs and margin for each SKU.

Staging checks must include successful purchase-to-active, duplicate/replayed billing event, provider timeout/retry, process restart during provisioning, failed provisioning compensation, renewal success/failure, suspend/resume, termination, and reconciliation of a deliberate Core/provider state mismatch. Use sandbox billing and disposable provider resources; retain redacted event IDs and state timelines.

## 4. Order release decision

Orders stay closed until all three sections have recorded passing evidence and the full end-to-end staging flow passes from customer checkout through provisioned service, renewal handling, recovery, and termination. Update `docs/PRODUCTION_IMPLEMENTATION_STATUS.md` with evidence and owner/date for each cleared blocker. The order endpoint must have an implemented lifecycle before any configuration flag can open it.
