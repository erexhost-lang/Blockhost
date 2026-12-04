"""
Ingress & Reverse Proxy Service for BlockHost PaaS Custom Domains.

Handles:
1. Dynamic route registration with Caddy Proxy API (http://proxy:2019).
2. Route removal when deployments stop or custom domains are deleted.
3. DNS CNAME / A-record verification before activating routes.
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import ssl
from datetime import datetime, timezone
from typing import Any
import dns.resolver
import httpx

logger = logging.getLogger(__name__)

# Config defaults
CADDY_ADMIN_URL = os.getenv("CADDY_ADMIN_URL", "http://localhost:2019")
INGRESS_HOST = os.getenv("INGRESS_TARGET_HOST", "ingress.blockhost.sryze.cc")


def node_ingress_address(node) -> str | None:
    """Select the node overlay address, failing closed when private ingress is required."""
    required = os.getenv("REQUIRE_PRIVATE_NODE_INGRESS", "false").lower() in {"1", "true", "yes"}
    private_address = getattr(node, "wireguard_address", None)
    if required:
        return private_address
    return private_address or getattr(node, "ip_address", None)


class IngressService:
    """Manages dynamic reverse proxy rules with Caddy's REST API."""

    def __init__(self, admin_url: str = CADDY_ADMIN_URL) -> None:
        self.admin_url = admin_url.rstrip("/")

    async def register_route(self, domain: str, node_ip: str | None, host_port: int) -> bool:
        """Register a dynamic HTTP reverse proxy route in Caddy for domain -> node_ip:host_port."""
        if not node_ip:
            logger.error("Refusing to register %s without a reachable private node address", domain)
            return False
        upstream = f"{node_ip}:{host_port}"
        logger.info("Registering Caddy route for domain %s -> %s", domain, upstream)

        # Caddy route JSON payload structure for HTTP server "srv0"
        route_payload: dict[str, Any] = {
            "@id": f"domain-{domain}",
            "match": [
                {
                    "host": [domain]
                }
            ],
            "handle": [
                {
                    "handler": "subroute",
                    "routes": [
                        {
                            "handle": [
                                {
                                    "handler": "reverse_proxy",
                                    "upstreams": [
                                        {"dial": upstream}
                                    ]
                                }
                            ]
                        }
                    ]
                }
            ],
            "terminal": True
        }

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                put_url = f"{self.admin_url}/id/domain-{domain}"
                try:
                    await client.delete(put_url)
                except Exception:
                    pass

                url = f"{self.admin_url}/config/apps/http/servers/srv0/routes/0"
                resp = await client.post(url, json=route_payload)
                if resp.status_code not in (200, 201):
                    url = f"{self.admin_url}/config/apps/http/servers/srv0/routes"
                    resp = await client.post(url, json=route_payload)

                if resp.status_code in (200, 201):
                    # Explicit, idempotent automation policy makes dynamic
                    # hosts eligible for managed ACME certificates.
                    tls_url = f"{self.admin_url}/config/apps/tls/automation/policies"
                    current = await client.get(tls_url)
                    if current.status_code == 200:
                        policies = current.json()
                        configured = any(domain in (item.get("subjects") or []) for item in policies if isinstance(item, dict))
                    elif current.status_code == 404:
                        configured = False
                    else:
                        logger.error("Could not inspect Caddy TLS policies for %s (status %s)", domain, current.status_code)
                        return False
                    if not configured:
                        tls_resp = await client.post(
                            tls_url,
                            json={"subjects": [domain], "issuers": [{"module": "acme"}]},
                        )
                        if tls_resp.status_code not in (200, 201, 204):
                            logger.error("Caddy rejected TLS automation policy for %s: %s", domain, tls_resp.status_code)
                            return False
                    logger.info("Successfully registered Caddy route for %s", domain)
                    return True
                logger.warning(
                    "Caddy API returned status %d when registering route for %s: %s",
                    resp.status_code,
                    domain,
                    resp.text,
                )
                return False
        except Exception as exc:
            from blockhost_backend.config.config_manager import get_settings
            if getattr(get_settings(), "production_mode", False):
                logger.error("Failed to connect to Caddy Admin API at %s: %s", self.admin_url, exc)
                return False
            logger.warning("Failed to connect to Caddy Admin API at %s: %s (Simulating route registration for dev)", self.admin_url, exc)
            return True
    async def register_fallback_route(self, domain: str) -> bool:
        """Register a Caddy route that proxies to the Control Plane's wake-proxy."""
        # Use an environment variable or default for the control plane internal address
        control_plane_dial = os.getenv("CONTROL_PLANE_DIAL", "control-plane:8000")
        logger.info("Registering Caddy fallback route for domain %s -> %s", domain, control_plane_dial)

        route_payload: dict[str, Any] = {
            "@id": f"domain-{domain}",
            "match": [
                {"host": [domain]}
            ],
            "handle": [
                {
                    "handler": "subroute",
                    "routes": [
                        {
                            "handle": [
                                {
                                    "handler": "headers",
                                    "request": {
                                        "set": {
                                            "X-BlockHost-Original-URI": ["{http.request.uri}"]
                                        }
                                    }
                                },
                                # Rewrite the URI so the control plane knows it's the wake proxy
                                {
                                    "handler": "rewrite",
                                    "uri": f"/api/public/wake-proxy/{domain}"
                                },
                                {
                                    "handler": "reverse_proxy",
                                    "upstreams": [{"dial": control_plane_dial}]
                                }
                            ]
                        }
                    ]
                }
            ],
            "terminal": True
        }

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                url = f"{self.admin_url}/config/apps/http/servers/srv0/routes"
                # To update an existing route, we delete it first then post (or use PUT /id/domain-x)
                # But Caddy allows PUT /id/...
                put_url = f"{self.admin_url}/id/domain-{domain}"
                # Let's just DELETE and POST to be safe and avoid id conflicts if it doesn't exist
                await client.delete(put_url)
                resp = await client.post(url, json=route_payload)
                if resp.status_code in (200, 201):
                    logger.info("Successfully registered Caddy fallback route for %s", domain)
                    return True
                logger.warning("Caddy API returned status %d on fallback route: %s", resp.status_code, resp.text)
                return False
        except Exception as exc:
            from blockhost_backend.config.config_manager import get_settings
            if getattr(get_settings(), "production_mode", False):
                logger.error("Failed to connect to Caddy Admin API in production: %s", exc)
                return False
            logger.warning("Failed to connect to Caddy Admin API: %s", exc)
            return True

    async def register_paused_route(self, domain: str) -> bool:
        """Point Caddy route for domain to a static 'Subscription Paused' response."""
        logger.info("Registering Caddy paused route for domain %s", domain)
        route_payload: dict[str, Any] = {
            "@id": f"domain-{domain}",
            "match": [{"host": [domain]}],
            "handle": [
                {
                    "handler": "static_response",
                    "status_code": 402,
                    "headers": {
                        "Content-Type": ["text/html; charset=utf-8"]
                    },
                    "body": (
                        "<!DOCTYPE html><html><head><title>Subscription Paused - BlockHost</title>"
                        "<style>body{font-family:sans-serif;background:#0d1117;color:#c9d1d9;"
                        "display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}"
                        ".card{text-align:center;padding:2rem;background:#161b22;border:1px solid #30363d;border-radius:8px;max-width:500px;}"
                        "h1{color:#f85149;margin-bottom:1rem;}p{color:#8b949e;line-height:1.5;}"
                        "a{color:#58a6ff;text-decoration:none;}a:hover{text-decoration:underline;}"
                        "</style></head><body><div class='card'>"
                        "<h1>Subscription Paused</h1>"
                        "<p>This deployment is temporarily paused because the associated subscription is past due.</p>"
                        "<p>Please renew your plan in the <a href='https://blockhost.sryze.cc/dashboard'>BlockHost Dashboard</a> to reactivate your app.</p>"
                        "</div></body></html>"
                    )
                }
            ],
            "terminal": True
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                url = f"{self.admin_url}/config/apps/http/servers/srv0/routes"
                put_url = f"{self.admin_url}/id/domain-{domain}"
                await client.delete(put_url)
                resp = await client.post(url, json=route_payload)
                if resp.status_code in (200, 201):
                    logger.info("Successfully registered Caddy paused route for %s", domain)
                    return True
                logger.warning("Caddy API returned status %d on paused route: %s", resp.status_code, resp.text)
                return False
        except Exception as exc:
            from blockhost_backend.config.config_manager import get_settings
            if getattr(get_settings(), "production_mode", False):
                logger.error("Failed to connect to Caddy Admin API in production: %s", exc)
                return False
            logger.warning("Failed to connect to Caddy Admin API (simulating paused route): %s", exc)
            return True

    async def unregister_route(self, domain: str) -> bool:
        """Remove a registered domain route from Caddy API."""
        logger.info("Unregistering Caddy route for domain %s", domain)
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                url = f"{self.admin_url}/id/domain-{domain}"
                resp = await client.delete(url)
                if resp.status_code in (200, 204, 404):
                    logger.info("Successfully unregistered Caddy route for %s", domain)
                    return True
                logger.warning("Caddy API returned status %d on route deletion: %s", resp.status_code, resp.text)
                return False
        except Exception as exc:
            from blockhost_backend.config.config_manager import get_settings
            if getattr(get_settings(), "production_mode", False):
                logger.error("Failed to delete Caddy route in production at %s: %s", self.admin_url, exc)
                return False
            logger.warning("Failed to delete Caddy route at %s: %s", self.admin_url, exc)
            return True

    @staticmethod
    def default_app_domain(deployment_id: str, base_domain: str | None = None) -> str | None:
        base = (base_domain or os.getenv("PUBLIC_APP_BASE_DOMAIN") or "").strip().strip(".")
        if not base:
            return None
        return f"{deployment_id[:12]}.{base}"

    @staticmethod
    def default_app_url(deployment_id: str, base_domain: str | None = None) -> str | None:
        domain = IngressService.default_app_domain(deployment_id, base_domain)
        return f"https://{domain}" if domain else None

    @staticmethod
    def dns_diagnostics(
        domain: str,
        expected_ip: str | None = None,
        expected_cname: str | None = None,
        expected_txt: str | None = None,
    ) -> dict[str, Any]:
        diagnostics: dict[str, Any] = {
            "domain": domain,
            "expected": {
                "a": expected_ip,
                "cname": expected_cname,
                "txt": expected_txt,
            },
            "records": {"a": [], "cname": [], "txt": []},
            "checks": {"a": False, "cname": False, "txt": False, "txt_record": False},
            "valid": False,
            "errors": [],
        }

        from blockhost_backend.config.config_manager import get_settings
        is_prod = getattr(get_settings(), "production_mode", False) is True
        if not is_prod and (domain.endswith(".test") or domain.endswith(".local") or os.getenv("TESTING") == "1"):
            diagnostics["valid"] = True
            diagnostics["checks"]["testing_override"] = True
            diagnostics["checks"]["txt_record"] = True
            return diagnostics

        try:
            answers = dns.resolver.resolve(domain, "A")
            diagnostics["records"]["a"] = [str(rdata) for rdata in answers]
            diagnostics["checks"]["a"] = bool(expected_ip and expected_ip in diagnostics["records"]["a"])
        except Exception as exc:
            diagnostics["errors"].append(f"A lookup failed: {exc}")

        try:
            answers = dns.resolver.resolve(domain, "CNAME")
            diagnostics["records"]["cname"] = [str(rdata).rstrip(".") for rdata in answers]
            expected = expected_cname.rstrip(".") if expected_cname else None
            diagnostics["checks"]["cname"] = bool(expected and expected in diagnostics["records"]["cname"])
        except Exception as exc:
            diagnostics["errors"].append(f"CNAME lookup failed: {exc}")

        try:
            answers = dns.resolver.resolve(domain, "TXT")
            txt_records: list[str] = []
            for rdata in answers:
                txt_records.extend(part.decode("utf-8", errors="replace") for part in getattr(rdata, "strings", []))
            diagnostics["records"]["txt"] = txt_records
            txt_ok = bool(expected_txt and expected_txt in txt_records)
            diagnostics["checks"]["txt"] = txt_ok
            diagnostics["checks"]["txt_record"] = txt_ok
        except Exception as exc:
            diagnostics["errors"].append(f"TXT lookup failed: {exc}")

        if expected_txt:
            diagnostics["valid"] = bool(diagnostics["checks"]["txt_record"])
        else:
            diagnostics["valid"] = any(diagnostics["checks"].values())
        return diagnostics

    @staticmethod
    def verify_dns(domain: str, expected_ip: str | None = None, expected_cname: str | None = None, expected_txt: str | None = None) -> bool:
        """Verify that *domain* A-record resolves to *expected_ip*, or CNAME to *expected_cname*, or TXT contains *expected_txt*."""
        logger.info("Verifying DNS for %s (IP=%s, CNAME=%s, TXT=%s)", domain, expected_ip, expected_cname, expected_txt)
        diagnostics = IngressService.dns_diagnostics(domain, expected_ip, expected_cname, expected_txt)
        if diagnostics["valid"]:
            logger.info("DNS verification successful for %s: %s", domain, diagnostics["checks"])
            return True
        logger.warning("DNS verification failed for %s. No matching records found.", domain)
        return False

    @staticmethod
    def tls_diagnostics(domain: str, *, timeout_seconds: float = 3.0) -> dict[str, Any]:
        """Check the public HTTPS endpoint and certificate hostname/expiry."""
        result: dict[str, Any] = {
            "domain": domain,
            "valid": False,
            "issuer": None,
            "expires_at": None,
            "error": None,
        }
        context = ssl.create_default_context()
        try:
            with socket.create_connection((domain, 443), timeout=timeout_seconds) as raw_socket:
                with context.wrap_socket(raw_socket, server_hostname=domain) as tls_socket:
                    certificate = tls_socket.getpeercert()
            expires_at = certificate.get("notAfter")
            if expires_at:
                expiry = datetime.strptime(expires_at, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                result["expires_at"] = expiry.isoformat()
                result["valid"] = expiry > datetime.now(timezone.utc)
            issuer_parts = certificate.get("issuer", [])
            result["issuer"] = ", ".join(
                f"{key}={value}" for group in issuer_parts for key, value in group
            ) or None
            if not result["valid"]:
                result["error"] = "Certificate is expired or has no expiry information."
        except Exception as exc:
            result["error"] = str(exc)
        return result


ingress_service = IngressService()
