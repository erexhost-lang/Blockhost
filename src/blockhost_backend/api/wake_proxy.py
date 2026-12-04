import logging
import asyncio
from collections.abc import Callable
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session
import httpx

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import AppDeployment, CustomDomain, DeploymentState
from blockhost_backend.services.agent_client import dispatch_task
from blockhost_backend.services.rate_limit import check_rate_limit, get_client_ip

logger = logging.getLogger(__name__)


def wake_rate_limit() -> Callable:
    """Public unauthenticated endpoint: strict per-IP ceiling (its own budget,
    independent of the admin limit) so nobody can keep suspended deployments
    waking and burning node compute."""
    def _dep(request: Request) -> None:
        check_rate_limit(
            f"rl:wake:{get_client_ip(request)}",
            limit=get_settings().rate_limit_wake_per_minute,
            window_seconds=60,
        )
    return _dep


router = APIRouter(dependencies=[Depends(wake_rate_limit())], prefix="/public/wake-proxy", tags=["WakeProxy"])

@router.api_route("/{domain}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
async def wake_proxy_handler(
    domain: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """Wake a suspended app once, then forward the original HTTP request."""
    logger.info("Wake proxy accessed for domain: %s", domain)
    
    deployment = None
    # 1. Find the deployment by custom domain
    custom_domain = db.execute(
        select(CustomDomain).where(CustomDomain.domain == domain)
    ).scalar_one_or_none()
    
    if custom_domain and custom_domain.deployment_id:
        deployment = db.get(AppDeployment, custom_domain.deployment_id)
    else:
        # 1b. Check if domain matches a default subdomain (*.{public_app_base_domain} or *.{apps_base_domain})
        settings = get_settings()
        dom_lower = domain.strip().strip(".").lower()
        for attr_name in ("apps_base_domain", "public_app_base_domain"):
            raw_base = getattr(settings, attr_name, "")
            if isinstance(raw_base, str):
                base_dom = raw_base.strip().strip(".").lower()
                if base_dom and dom_lower.endswith(f".{base_dom}"):
                    prefix = dom_lower[: -(len(base_dom) + 1)]
                    if prefix and "." not in prefix:
                        all_deps = db.execute(select(AppDeployment)).scalars().all()
                        for candidate in all_deps:
                            cid = str(candidate.id).lower()
                            if cid[:12] == prefix or cid.split("-")[0][:12] == prefix or cid == prefix:
                                deployment = candidate
                                break
                    if deployment:
                        break

    if not deployment:
        raise HTTPException(status_code=404, detail="Domain not found or not linked to a deployment")
        
    if deployment.state == DeploymentState.suspended:
        # Compare-and-set is the single-flight gate across API workers.
        claimed = db.execute(
            update(AppDeployment)
            .where(
                AppDeployment.id == deployment.id,
                AppDeployment.state == DeploymentState.suspended,
            )
            .values(state=DeploymentState.building)
        )
        db.commit()
        if claimed.rowcount:
            task = dispatch_task(
                "blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(deployment.id)
            )
            if task is None:
                db.execute(
                    update(AppDeployment)
                    .where(AppDeployment.id == deployment.id, AppDeployment.state == DeploymentState.building)
                    .values(state=DeploymentState.suspended)
                )
                db.commit()
                raise HTTPException(status_code=503, detail="App wake could not be queued; retry shortly.", headers={"Retry-After": "3"})

    # Caddy records the incoming URI before rewriting to this endpoint. The
    # original HTTP method and body are preserved by reverse_proxy.
    original_uri = request.headers.get("x-blockhost-original-uri", "/")
    if not original_uri.startswith("/") or original_uri.startswith("//"):
        original_uri = "/"

    deadline = asyncio.get_running_loop().time() + 10.0
    while asyncio.get_running_loop().time() < deadline:
        db.refresh(deployment)
        if deployment.state == DeploymentState.running and deployment.node and deployment.host_port:
            break
        if deployment.state in (DeploymentState.error, DeploymentState.stopped, DeploymentState.quota_exceeded):
            break
        await asyncio.sleep(0.25)

    db.refresh(deployment)
    if deployment.state != DeploymentState.running or not deployment.node or not deployment.host_port:
        return Response(
            content="Application is starting. Retry the original request shortly.",
            status_code=503,
            headers={"Retry-After": "3", "Cache-Control": "no-store"},
        )

    upstream_host = deployment.node_ip
    if not upstream_host:
        raise HTTPException(status_code=503, detail="App node has no registered private ingress address")
    upstream = f"http://{upstream_host}:{deployment.host_port}{original_uri}"
    forward_headers = {
        key: value for key, value in request.headers.items()
        if key.lower() not in {"host", "connection", "content-length", "transfer-encoding", "x-blockhost-original-uri"}
    }
    forward_headers["host"] = domain
    try:
        async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
            upstream_request = client.build_request(
                request.method, upstream, headers=forward_headers, content=request.stream()
            )
            upstream_response = await client.send(upstream_request)
            body = await upstream_response.aread()
            response_headers = {
                key: value for key, value in upstream_response.headers.items()
                if key.lower() not in {"connection", "transfer-encoding", "content-length", "keep-alive"}
            }
            return Response(body, status_code=upstream_response.status_code, headers=response_headers)
    except httpx.HTTPError as exc:
        logger.warning("Wake proxy could not reach deployment %s: %s", deployment.id, exc)
        return Response(
            content="Application is starting. Retry the original request shortly.",
            status_code=503,
            headers={"Retry-After": "3", "Cache-Control": "no-store"},
        )

