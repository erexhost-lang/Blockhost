"""Background worker that sleeps idle servers locally on the node."""

import logging
import threading
import time
from datetime import timedelta, timezone

from sqlalchemy import select, update

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import SessionLocal
from blockhost_backend.database.schema import Server, ServerState, utcnow
from blockhost_backend.orchestrator.lifecycle_manager import get_server_lifecycle_orchestrator
from blockhost_backend.services.agent_client import agent_base_url, agent_headers, agent_verify_kwargs

logger = logging.getLogger(__name__)

SLEEP_INTERVAL_SECONDS = 300  # 5 minutes
IDLE_TIMEOUT_MINUTES = 15


def _suspend_owner_deployments_for_cap(db, owner_id, reason: str | None, settings) -> int:
    """Stop and mark every running app of a user whose spend cap/allowance is exhausted.

    Mirrors the idle-suspend machinery (agent /stop + fallback ingress routes)
    but sets state=quota_exceeded so the UI shows the truthful cause. Returns
    the number of deployments suspended.
    """
    import asyncio

    import httpx

    from blockhost_backend.database.schema import (
        AppDeployment,
        CustomDomain,
        DeploymentState,
        DomainStatus,
    )
    from blockhost_backend.services.ingress import IngressService, ingress_service

    running = db.execute(
        select(AppDeployment).where(
            AppDeployment.owner_id == owner_id,
            AppDeployment.state == DeploymentState.running,
            AppDeployment.node_id != None,
        )
    ).scalars().all()

    suspended = 0
    loop = asyncio.new_event_loop()
    try:
        for dep in running:
            try:
                if dep.node:
                    stop_url = f"{agent_base_url(dep.node)}/agent/deployments/{dep.id}/stop"
                    try:
                        with httpx.Client(timeout=10.0, trust_env=False, **agent_verify_kwargs()) as client:
                            client.post(stop_url, headers=agent_headers(dep.node))
                    except Exception as stop_err:
                        logger.warning(
                            "[auto-sleeper] Agent stop failed for capped deployment %s: %s", dep.id, stop_err
                        )

                dep.state = DeploymentState.quota_exceeded
                dep.error_message = reason or "Monthly spend cap reached."

                active_domains = db.execute(
                    select(CustomDomain).where(
                        CustomDomain.deployment_id == dep.id,
                        CustomDomain.status == DomainStatus.active,
                    )
                ).scalars().all()
                domains = [cd.domain for cd in active_domains]
                default_domain = IngressService.default_app_domain(str(dep.id), settings.public_app_base_domain)
                if default_domain:
                    domains.append(default_domain)
                for domain in set(domains):
                    try:
                        loop.run_until_complete(ingress_service.register_fallback_route(domain))
                    except Exception as route_err:
                        logger.warning(
                            "[auto-sleeper] Fallback route registration failed for %s: %s", domain, route_err
                        )
                suspended += 1
                logger.warning(
                    "[auto-sleeper] Suspended deployment %s (owner %s): spend cap reached", dep.id, owner_id
                )
            except Exception as dep_err:
                logger.warning("[auto-sleeper] Failed to suspend capped deployment %s: %s", dep.id, dep_err)
                db.rollback()
    finally:
        loop.close()

    if suspended:
        db.commit()
    return suspended


def _auto_sleeper_cycle() -> None:
    """Find idle servers and suspend them locally (no S3 backup)."""
    settings = get_settings()
    cutoff_time = utcnow() - timedelta(minutes=IDLE_TIMEOUT_MINUTES)
    
    with SessionLocal() as db:
        # 1. Find all running servers with 0 players that haven't been active
        idle_servers = db.execute(
            select(Server).where(
                Server.state == ServerState.running,
                Server.players_online == 0,
                Server.last_activity < cutoff_time
            )
        ).scalars().all()
        
        if idle_servers:
            orchestrator = get_server_lifecycle_orchestrator()

            for server in idle_servers:
                sid = str(server.id)
                logger.info("[auto-sleeper] Suspending idle server %s (last active: %s)", sid, server.last_activity)

                try:
                    # 2. Stop the systemd process using the orchestrator
                    # stop_server expects a Server object, not a string!
                    # It also sets server.state = ServerState.suspended internally.
                    orchestrator.stop_server(server)

                    # 3. Refresh RAM tracking on the node
                    if server.node_id:
                        from blockhost_backend.services.node_capacity import refresh_node_allocated_ram
                        refresh_node_allocated_ram(db, server.node_id)
                    db.commit()

                except Exception as e:
                    logger.error("[auto-sleeper] Failed to sleep server %s: %s", sid, e)
                    db.rollback()

        # 4. Check for idle AppDeployments
        from blockhost_backend.database.schema import AppDeployment, DeploymentState, CustomDomain, DomainStatus
        import httpx
        import asyncio
        
        idle_deployments = db.execute(
            select(AppDeployment).where(
                AppDeployment.state == DeploymentState.running,
                AppDeployment.node_id != None
            )
        ).scalars().all()

        # Spend-cap / allowance enforcement runs once per owner per cycle,
        # after their usage has been metered below.
        spend_checked_owners: set = set()

        for dep in idle_deployments:
            if not dep.node:
                continue
            did = str(dep.id)
            agent_url = f"{agent_base_url(dep.node)}/agent/deployments/{did}/network-rx"

            # Meter usage and enforce subscription allowances for each account.
            try:
                from blockhost_backend.services.platform_billing import (
                    enforce_spend_limits,
                    get_entitlements,
                    meter_deployment,
                )
            except ImportError:
                meter_deployment = lambda *a, **kw: None
                enforce_spend_limits = lambda *a, **kw: None
                get_entitlements = lambda *a, **kw: {"auto_sleep_minutes": None}

            try:
                with httpx.Client(timeout=5.0, trust_env=False, **agent_verify_kwargs()) as client:
                    resp = client.get(
                        agent_url,
                        headers=agent_headers(dep.node)
                    )
                    if resp.status_code != 200:
                        continue
                    rx_bytes = resp.json().get("rx_bytes", 0)

                    # Auto-sleep is a plan entitlement: Hobby scales to zero,
                    # Pro/Enterprise never sleep (cold start prevention).
                    ent = get_entitlements(db, dep.owner_id)
                    auto_sleep_minutes = ent.get("auto_sleep_minutes")
                    now = utcnow()
                    has_activity = dep.last_network_rx is None or rx_bytes != dep.last_network_rx
                    if dep.last_activity_at is None or has_activity:
                        dep.last_activity_at = now
                    meter_deployment(db, dep, rx_bytes=rx_bytes, cycle_seconds=SLEEP_INTERVAL_SECONDS)

                    # Spend cap / Hobby allowance check (once per owner per cycle).
                    # Suspends ALL of the owner's running apps when the cap binds —
                    # this is the hard safety net that stops runaway overage.
                    if dep.owner_id not in spend_checked_owners:
                        spend_checked_owners.add(dep.owner_id)
                        cap_result = enforce_spend_limits(db, dep.owner_id)
                        if cap_result["capped"]:
                            db.commit()
                            _suspend_owner_deployments_for_cap(db, dep.owner_id, cap_result["reason"], settings)
                            continue

                    if auto_sleep_minutes is None:
                        # Pro/Enterprise: cold start prevention — never suspend.
                        db.commit()
                        continue

                    last_activity = dep.last_activity_at
                    if last_activity and last_activity.tzinfo is None:
                        last_activity = last_activity.replace(tzinfo=timezone.utc)
                    if last_activity and (now - last_activity) >= timedelta(minutes=max(0, int(auto_sleep_minutes))):
                        # Atomically claim the suspension so overlapping worker
                        # cycles cannot issue duplicate stop operations.
                        logger.info("[auto-sleeper] Suspending idle AppDeployment %s", did)
                        claimed = db.execute(
                            update(AppDeployment)
                            .where(AppDeployment.id == dep.id, AppDeployment.state == DeploymentState.running)
                            .values(state=DeploymentState.suspended)
                        )
                        db.commit()
                        if not claimed.rowcount:
                            continue
                        stop_url = f"{agent_base_url(dep.node)}/agent/deployments/{did}/stop"
                        try:
                            client.post(stop_url, headers=agent_headers(dep.node)).raise_for_status()
                        except Exception:
                            db.execute(
                                update(AppDeployment)
                                .where(AppDeployment.id == dep.id, AppDeployment.state == DeploymentState.suspended)
                                .values(state=DeploymentState.running, last_activity_at=utcnow())
                            )
                            db.commit()
                            raise

                        # 3. Register fallback route for custom domains
                        from blockhost_backend.services.ingress import IngressService, ingress_service
                        active_domains = db.execute(
                            select(CustomDomain).where(
                                CustomDomain.deployment_id == dep.id,
                                CustomDomain.status == DomainStatus.active
                            )
                        ).scalars().all()
                        domains = [cd.domain for cd in active_domains]
                        default_domain = IngressService.default_app_domain(
                            str(dep.id), settings.public_app_base_domain
                        )
                        if default_domain:
                            domains.append(default_domain)

                        # Since we are in a sync loop, we must run the async registration
                        loop = asyncio.new_event_loop()
                        for domain in set(domains):
                            loop.run_until_complete(ingress_service.register_fallback_route(domain))
                        loop.close()

                    db.commit()
            except Exception as e:
                logger.warning("[auto-sleeper] Failed to check/sleep deployment %s: %s", did, e)
                db.rollback()

        # 5. Check whether a low-utilization node should be consolidated.
        from blockhost_backend.edition import EDITION
        if EDITION == "hosted":
            try:
                from blockhost_backend.database.schema import Node, NodeState
                from blockhost_backend.services.node_rebalancer import _node_active_ram_ratio, _rebalance_cycle
                
                online_nodes = db.execute(select(Node).where(Node.status == NodeState.online)).scalars().all()
                needs_rebalance = False
                for node in online_nodes:
                    ratio = _node_active_ram_ratio(node, db)
                    if 0 < ratio < 0.10:
                        logger.info("[auto-sleeper] Node %s active RAM ratio is %.1f%% — triggering rebalancer for consolidation", node.name, ratio * 100)
                        needs_rebalance = True
                        break
                        
                if needs_rebalance:
                    try:
                        # Trigger it in a new thread so we don't block the sleeper loop
                        threading.Thread(target=_rebalance_cycle, name="auto-triggered-rebalance").start()
                    except Exception as e:
                        logger.error("[auto-sleeper] Failed to trigger rebalance cycle: %s", e)
            except ImportError:
                pass


def _auto_sleeper_loop() -> None:
    """Background daemon loop."""
    logger.info("Auto-Sleeper started (interval=%ds, timeout=%dm)", SLEEP_INTERVAL_SECONDS, IDLE_TIMEOUT_MINUTES)
    while True:
        try:
            time.sleep(SLEEP_INTERVAL_SECONDS)
            _auto_sleeper_cycle()
        except Exception:
            logger.exception("Auto-sleeper cycle failed")


_sleeper_started = False
_start_lock = threading.Lock()


def start_auto_sleeper_once() -> None:
    global _sleeper_started
    with _start_lock:
        if _sleeper_started:
            return
        _sleeper_started = True

    t = threading.Thread(target=_auto_sleeper_loop, daemon=True, name="AutoSleeper")
    t.start()
