"""
Custom Domain Management API for PaaS Web App Deployments.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import AppDeployment, CustomDomain, DeploymentState, DomainStatus, Node, User
from blockhost_backend.services.ingress import ingress_service
from blockhost_backend.services.rate_limit import check_rate_limit
try:
    from blockhost_backend.services.platform_billing import get_entitlements
except ImportError:
    from blockhost_backend.services.plan_limits import get_entitlements

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["custom_domains"])

# RFC 1035 / RFC 1123 domain regex
_DOMAIN_REGEX = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

RESERVED_SUBDOMAINS = {
    "admin", "administrator", "api", "auth", "login", "signin", "signup",
    "billing", "payment", "checkout", "dashboard", "portal", "secure",
    "verification", "verify", "support", "help", "root", "system", "status",
    "mail", "email", "smtp", "account", "settings", "paypal", "stripe",
    "coinbase", "binance", "metamask", "apple", "google"
}

class CreateDomainRequest(BaseModel):
    domain: str = Field(..., json_schema_extra={"example": "app.example.com"})

    @field_validator("domain")
    @classmethod
    def validate_domain_name(cls, v: str) -> str:
        domain = v.strip().lower()
        if not _DOMAIN_REGEX.match(domain):
            raise ValueError("Invalid domain name format. Must be a valid hostname like app.example.com")
        
        # Anti-phishing check for platform subdomains
        for suffix in [".blockhost.io", ".blockhost.sryze.cc"]:
            if domain.endswith(suffix):
                sub = domain[:-len(suffix)].split(".")[-1]
                if sub in RESERVED_SUBDOMAINS:
                    raise ValueError(f"Domain prefix '{sub}' is reserved to prevent brand impersonation.")
        return domain


class DomainOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    deployment_id: uuid.UUID
    domain: str
    status: DomainStatus
    verification_token: str
    ssl_active: bool
    error_message: str | None = None
    dns_instructions: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_deployment_for_user(deployment_id: uuid.UUID, user: User, db: Session) -> AppDeployment:
    deployment = db.get(AppDeployment, deployment_id)
    if not deployment or deployment.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


def _domain_out(domain_rec: CustomDomain) -> DomainOut:
    out = DomainOut.model_validate(domain_rec)
    settings = get_settings()
    cname_target = getattr(settings, "public_ingress_domain", "")
    ingress_ip = getattr(settings, "public_ingress_ipv4", "")
    route_record = (
        f"CNAME  Host: {domain_rec.domain}  Value: {cname_target}"
        if cname_target
        else f"A      Host: {domain_rec.domain}  Value: {ingress_ip or 'contact support for ingress target'}"
    )
    out.dns_instructions = f"{route_record}\nTXT    Host: {domain_rec.domain}  Value: blockhost-verify={domain_rec.verification_token}"
    return out


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post(
    "/deployments/{deployment_id}/domains",
    response_model=DomainOut,
    status_code=status.HTTP_201_CREATED,
)
def attach_custom_domain(
    deployment_id: uuid.UUID,
    payload: CreateDomainRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DomainOut:
    """Attach a new custom domain to a deployment in pending_dns status."""
    deployment = _get_deployment_for_user(deployment_id, user, db)
    settings = get_settings()

    for attr_name in ("apps_base_domain", "public_app_base_domain"):
        raw_base = getattr(settings, attr_name, "")
        if isinstance(raw_base, str):
            base_dom = raw_base.strip().strip(".").lower()
            if base_dom and (payload.domain == base_dom or payload.domain.endswith(f".{base_dom}")):
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot register custom domain under platform domain '{base_dom}'",
                )

    # Custom domains are a Pro feature.
    ent = get_entitlements(db, user.id)
    if not ent.get("custom_domains"):
        raise HTTPException(
            status_code=402,
            detail="Custom domains are available on the Pro plan. Upgrade to attach your own domain.",
        )

    # Check if domain already attached to any deployment
    existing = db.execute(
        select(CustomDomain).where(CustomDomain.domain == payload.domain)
    ).scalars().first()
    if existing:
        if existing.deployment_id == deployment.id:
            raise HTTPException(status_code=409, detail="Domain is already attached to this deployment")
        raise HTTPException(status_code=409, detail="Domain is already registered to another deployment")

    token = uuid.uuid4().hex
    domain_rec = CustomDomain(
        deployment_id=deployment.id,
        domain=payload.domain,
        status=DomainStatus.pending_dns,
        verification_token=token,
        ssl_active=False,
    )
    db.add(domain_rec)
    db.commit()
    db.refresh(domain_rec)
    logger.info("Attached domain %s (token=%s) to deployment %s", payload.domain, token, deployment.id)
    
    return _domain_out(domain_rec)


add_custom_domain = attach_custom_domain


@router.get("/domains/availability")
def check_resold_domain_availability(
    domain: str = Query(..., min_length=1, max_length=253),
    user: User = Depends(get_current_user),
) -> dict:
    """Check a domain at ResellerClub without creating an order or charge."""
    check_rate_limit(f"rl:domain-availability:{user.id}", limit=30, window_seconds=60)
    normalized = domain.strip().lower().rstrip(".")
    if "." in normalized:
        if not _DOMAIN_REGEX.fullmatch(normalized):
            raise HTTPException(status_code=422, detail="Enter a valid domain name or name such as example.com or blockhost.")
        name, tld = normalized.rsplit(".", 1)
        tlds = (tld,)
    else:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", normalized):
            raise HTTPException(status_code=422, detail="Enter a valid domain name, such as blockhost.")
        name = normalized
        from blockhost_backend.services.resellerclub import DEFAULT_TLDS
        tlds = DEFAULT_TLDS
    try:
        from blockhost_backend.services.resellerclub import (
            ResellerClubError,
            check_domain_suggestions,
        )

        return check_domain_suggestions(name, tlds)
    except ResellerClubError as exc:
        detail = str(exc)
        code = 503 if "not configured" in detail.lower() else 502
        raise HTTPException(status_code=code, detail=detail) from exc



@router.get(
    "/deployments/{deployment_id}/domains",
    response_model=List[DomainOut],
)
def list_custom_domains(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DomainOut]:
    """List all custom domains attached to a deployment."""
    deployment = _get_deployment_for_user(deployment_id, user, db)
    domains = db.execute(
        select(CustomDomain).where(CustomDomain.deployment_id == deployment.id).order_by(CustomDomain.created_at.desc())
    ).scalars().all()
    return [_domain_out(d) for d in domains]


@router.post(
    "/domains/{domain_id}/verify",
    response_model=DomainOut,
)
async def verify_custom_domain(
    domain_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DomainOut:
    """Verify CNAME / DNS records for a domain and activate reverse proxy routing if container is running."""
    domain_rec = db.get(CustomDomain, domain_id)
    if not domain_rec:
        raise HTTPException(status_code=404, detail="Domain not found")

    deployment = _get_deployment_for_user(domain_rec.deployment_id, user, db)

    # Verify DNS
    settings = get_settings()
    expected_ip = getattr(settings, "public_ingress_ipv4", "127.0.0.1")
    expected_cname = getattr(settings, "public_ingress_domain", None)
    expected_txt = f"blockhost-verify={domain_rec.verification_token}"
    
    diagnostics = ingress_service.dns_diagnostics(
        domain_rec.domain, 
        expected_ip=expected_ip, 
        expected_cname=expected_cname, 
        expected_txt=expected_txt
    )
    if not diagnostics["valid"]:
        domain_rec.status = DomainStatus.failed
        domain_rec.error_message = f"DNS record for {domain_rec.domain} does not point to ingress host."
        db.commit()
        db.refresh(domain_rec)
        raise HTTPException(
            status_code=400,
            detail={
                "message": f"DNS verification failed for {domain_rec.domain}.",
                "diagnostics": diagnostics,
            },
        )

    # If the deployment container is currently running and has a node, register route in Caddy immediately
    if deployment.state == DeploymentState.running and deployment.host_port and deployment.node_id:
        node = db.get(Node, deployment.node_id)
        if node:
            from blockhost_backend.services.ingress import node_ingress_address
            registered = await ingress_service.register_route(
                domain=domain_rec.domain,
                node_ip=node_ingress_address(node),
                host_port=deployment.host_port,
            )
            if not registered:
                domain_rec.error_message = "DNS is correct, but the ingress proxy could not register this domain."
                db.commit()
                raise HTTPException(status_code=502, detail=domain_rec.error_message)

    domain_rec.status = DomainStatus.active
    tls = ingress_service.tls_diagnostics(domain_rec.domain)
    domain_rec.ssl_active = tls["valid"]
    domain_rec.error_message = None if tls["valid"] else "DNS verified; TLS certificate is still pending or unavailable. Check again shortly."

    db.commit()
    db.refresh(domain_rec)
    logger.info("Successfully verified and activated domain %s", domain_rec.domain)
    return _domain_out(domain_rec)


@router.get("/domains/{domain_id}/diagnostics")
def get_domain_diagnostics(
    domain_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    domain_rec = db.get(CustomDomain, domain_id)
    if not domain_rec:
        raise HTTPException(status_code=404, detail="Domain not found")
    _get_deployment_for_user(domain_rec.deployment_id, user, db)

    settings = get_settings()
    diagnostics = ingress_service.dns_diagnostics(
        domain_rec.domain,
        expected_ip=settings.public_ingress_ipv4 or None,
        expected_cname=settings.public_ingress_domain or None,
        expected_txt=f"blockhost-verify={domain_rec.verification_token}",
    )
    tls = ingress_service.tls_diagnostics(domain_rec.domain)
    domain_rec.ssl_active = tls["valid"]
    if tls["valid"]:
        domain_rec.error_message = None
    elif diagnostics["valid"]:
        domain_rec.error_message = "DNS is verified; the TLS certificate is pending or unavailable."
    db.commit()
    return {"dns": diagnostics, "tls": tls, "status": domain_rec.status.value}


@router.delete(
    "/domains/{domain_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def detach_custom_domain(
    domain_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Detach a custom domain and remove its dynamic route from the proxy."""
    domain_rec = db.get(CustomDomain, domain_id)
    if not domain_rec:
        raise HTTPException(status_code=404, detail="Domain not found")

    _get_deployment_for_user(domain_rec.deployment_id, user, db)

    # Unregister route from Caddy
    await ingress_service.unregister_route(domain_rec.domain)

    db.delete(domain_rec)
    db.commit()
    logger.info("Detached and purged domain %s (id=%s)", domain_rec.domain, domain_id)


@router.get(
    "/domains/{domain_id}/ssl-status",
)
async def get_domain_ssl_status(
    domain_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return the SSL provisioning status for a domain."""
    domain_rec = db.get(CustomDomain, domain_id)
    if not domain_rec:
        raise HTTPException(status_code=404, detail="Domain not found")
        
    _get_deployment_for_user(domain_rec.deployment_id, user, db)
    
    tls = ingress_service.tls_diagnostics(domain_rec.domain)
    domain_rec.ssl_active = tls["valid"]
    db.commit()
    return {
        "domain": domain_rec.domain,
        "ssl_active": tls["valid"],
        "status": "active" if tls["valid"] else "pending",
        "tls": tls,
    }
