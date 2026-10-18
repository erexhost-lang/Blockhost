"""Background worker that sleeps idle servers locally on the node."""

import logging
import threading
import time
from datetime import timedelta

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
    from blockhost_backend.services.ingress import ingress_service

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
                    stop_url = f"http://{dep.node.ip_address}:{dep.node.agent_port}/agent/deployments/{dep.id}/stop"
                    try:
                        with httpx.Client(timeout=10.0) as client:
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
                for cd in active_domains:
                    try:
                        loop.run_until_complete(ingress_service.register_fallback_route(cd.domain))
                    except Exception as route_err:
                        logger.warning(
                            "[auto-sleeper] Fallback route registration failed for %s: %s", cd.domain, route_err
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
            agent_url = f"http://{dep.node.ip_address}:{dep.node.agent_port}/agent/deployments/{did}/network-rx"

            # Metered usage (compute GB-hr + bandwidth GB delta) for every plan tier.
            from blockhost_backend.edition import EDITION
            if EDITION == "personal":
                meter_deployment = lambda *a, **kw: None
                enforce_spend_limits = lambda *a, **kw: None
                get_entitlements = lambda *a, **kw: {"auto_sleep_minutes": None}
            else:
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
                with httpx.Client(timeout=5.0) as client:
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
                    is_idle = dep.last_network_rx is not None and rx_bytes == dep.last_network_rx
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

                    if is_idle:
                        # It's idle!
                        logger.info("[auto-sleeper] Suspending idle AppDeployment %s", did)

                        # 1. Stop it on agent
                        stop_url = f"http://{dep.node.ip_address}:{dep.node.agent_port}/agent/deployments/{did}/stop"
                        client.post(stop_url, headers=agent_headers(dep.node))

                        # 2. Update DB
                        dep.state = DeploymentState.suspended

                        # 3. Register fallback route for custom domains
                        from blockhost_backend.services.ingress import ingress_service
                        active_domains = db.execute(
                            select(CustomDomain).where(
                                CustomDomain.deployment_id == dep.id,
                                CustomDomain.status == DomainStatus.active
                            )
                        ).scalars().all()

                        # Since we are in a sync loop, we must run the async registration
                        loop = asyncio.new_event_loop()
                        for cd in active_domains:
                            loop.run_until_complete(ingress_service.register_fallback_route(cd.domain))
                        loop.close()

                    db.commit()
            except Exception as e:
                logger.warning("[auto-sleeper] Failed to check/sleep deployment %s: %s", did, e)
                db.rollback()

        # 5. Check if any node became very empty (<10% active RAM) to trigger consolidation (Reseller only)
        from blockhost_backend.edition import EDITION
        if EDITION == "reseller":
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
