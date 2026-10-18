"""Contabo Cloud API client for Dedicated VPS and Cloud Node provisioning.

Extends Contabo OAuth2 flow with instance lifecycle management:
create, get, list, resize, start, stop, reinstall, and delete.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import httpx

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.services.cloud.cloud_provider import CloudProvider

logger = logging.getLogger(__name__)

_TOKEN_URL = "https://auth.contabo.com/auth/realms/contabo/protocol/openid-connect/token"
_BASE_URL = "https://api.contabo.com/v1"
_TOKEN_SAFETY_MARGIN = 60.0  # refresh 60s before expiry


class ContaboError(Exception):
    """Supplier API failure — callers turn this into failed provisioning / reclamation."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ContaboInstance:
    """Normalized representation of a Contabo VPS instance."""

    def __init__(
        self,
        id: str,
        status: str,
        ipv4: str | None,
        ipv6: str | None,
        region: str | None,
        product_id: str | None,
    ):
        self.id = id
        self.status = status
        self.ipv4 = ipv4
        self.ipv6 = ipv6
        self.region = region
        self.product_id = product_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "ipv4": self.ipv4,
            "ipv6": self.ipv6,
            "region": self.region,
            "product_id": self.product_id,
        }


def _normalize(raw: dict[str, Any] | Any) -> ContaboInstance:
    """Defensively parses Contabo v1 instance responses."""
    if not isinstance(raw, dict):
        return ContaboInstance(id="", status="unknown", ipv4=None, ipv6=None, region=None, product_id=None)

    data = raw.get("data", [raw])
    item = data[0] if isinstance(data, list) and data else raw

    ip_config = item.get("ipConfig") or {}
    v4 = (ip_config.get("v4") or {}).get("ip")
    v6 = (ip_config.get("v6") or {}).get("ip")
    status = item.get("status") or item.get("statusCode") or "unknown"
    return ContaboInstance(
        id=str(item.get("instanceId") or item.get("id") or ""),
        status=str(status),
        ipv4=v4,
        ipv6=v6,
        region=item.get("region"),
        product_id=str(item.get("productId")) if item.get("productId") is not None else None,
    )


class ContaboProvider(CloudProvider):
    """Contabo Cloud VPS API provider."""

    def __init__(self, settings: Any = None):
        self.settings = settings or get_settings()
        self.client_id = getattr(self.settings, "contabo_client_id", None)
        self.client_secret = getattr(self.settings, "contabo_client_secret", None)
        self.api_user = getattr(self.settings, "contabo_api_user", None)
        self.api_password = getattr(self.settings, "contabo_api_password", None)

        self._token: str | None = None
        self._token_exp: float = 0.0

    def _get_token(self) -> str:
        now = time.monotonic()
        if self._token and now < self._token_exp:
            return self._token

        if not all([self.client_id, self.client_secret, self.api_user, self.api_password]):
            raise ContaboError("Contabo API credentials are not configured")

        try:
            resp = httpx.post(
                _TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "password",
                    "username": self.api_user,
                    "password": self.api_password,
                },
                timeout=15.0,
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise ContaboError(f"Contabo auth failed: {e}") from e

        payload = resp.json()
        self._token = payload.get("access_token")
        if not self._token:
            raise ContaboError("Contabo auth returned no access_token")
        self._token_exp = now + float(payload.get("expires_in", 300)) - _TOKEN_SAFETY_MARGIN
        return self._token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._get_token()}",
            "x-request-id": "blockhost",
            "x-trace-id": "blockhost",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            resp = httpx.request(method, f"{_BASE_URL}{path}", headers=self._headers(), timeout=30.0, **kwargs)
        except httpx.HTTPError as e:
            raise ContaboError(f"Contabo request failed: {method} {path}: {e}") from e

        if resp.status_code >= 400:
            if resp.status_code in (401, 403):
                self._token = None
            raise ContaboError(
                f"Contabo {method} {path} -> {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )
        return resp

    # --- Instance Operations ---

    def create_instance(
        self,
        region: str = "EU",
        instance_type: Optional[str] = None,
        image_id: str = "ubuntu-24.04",
        ssh_key: Optional[str] = None,
        node_token: Optional[str] = None,
        product_id: Optional[str] = None,
        root_password: Optional[str] = None,
    ) -> str:
        """Create or order a Contabo VPS; returns instanceId."""
        pid = product_id or instance_type or "V45"
        payload: dict[str, Any] = {
            "region": region,
            "productId": pid,
            "imageId": image_id,
        }
        if root_password:
            payload["password"] = root_password
        if ssh_key:
            payload["sshKeys"] = [ssh_key]
        if node_token:
            from blockhost_backend.services.cloud.cloud_init import generate_cloud_init
            payload["userData"] = generate_cloud_init(node_token)

        resp = self._request("POST", "/compute/instances", json=payload)
        instance = _normalize(resp.json())
        if not instance.id:
            raise ContaboError(f"Contabo create returned no instanceId: {resp.text[:300]}")
        logger.info("Contabo instance %s created (region=%s product=%s)", instance.id, region, pid)
        return instance.id

    def get_instance(self, instance_id: str) -> ContaboInstance:
        resp = self._request("GET", f"/compute/instances/{instance_id}")
        return _normalize(resp.json())

    def get_instance_ip(self, instance_id: str) -> str:
        instance = self.get_instance(instance_id)
        if not instance.ipv4:
            raise ValueError("Instance does not have a public IPv4 address yet.")
        return instance.ipv4

    def list_instances(self) -> list[ContaboInstance]:
        resp = self._request("GET", "/compute/instances", params={"size": 100, "pagenum": 1})
        body = resp.json()
        items = body.get("data", []) if isinstance(body, dict) else body
        return [_normalize({"data": [item]}) for item in items]

    def resize_instance(self, instance_id: str, product_id: str) -> None:
        self._request("PATCH", f"/compute/instances/{instance_id}", json={"productId": product_id})

    def start_instance(self, instance_id: str) -> None:
        logger.info("Starting Contabo instance: %s", instance_id)
        # Contabo accepts both POST /actions/start and POST /start depending on revision
        try:
            self._request("POST", f"/compute/instances/{instance_id}/actions/start")
        except ContaboError:
            self._request("POST", f"/compute/instances/{instance_id}/start")

    def stop_instance(self, instance_id: str) -> None:
        logger.info("Stopping Contabo instance: %s", instance_id)
        try:
            self._request("POST", f"/compute/instances/{instance_id}/actions/stop")
        except ContaboError:
            self._request("POST", f"/compute/instances/{instance_id}/stop")

    def reinstall_instance(
        self,
        instance_id: str,
        image_id: str = "ubuntu-24.04",
        root_password: Optional[str] = None,
    ) -> None:
        """Reinstall clean OS image on an existing instance for reclamation."""
        logger.info("Reinstalling Contabo instance %s with image %s", instance_id, image_id)
        payload: dict[str, Any] = {"imageId": image_id}
        if root_password:
            payload["password"] = root_password

        try:
            self._request("PUT", f"/compute/instances/{instance_id}", json=payload)
        except ContaboError as err:
            logger.warning("PUT /compute/instances/%s failed (%s), trying reinstall action", instance_id, err)
            try:
                self._request("POST", f"/compute/instances/{instance_id}/actions/reinstall", json=payload)
            except ContaboError:
                # If reinstall is not permitted or fails, stop instance to avoid resource abuse
                self.stop_instance(instance_id)

    def delete_instance(self, instance_id: str) -> None:
        logger.info("Deleting Contabo instance: %s", instance_id)
        self._request("DELETE", f"/compute/instances/{instance_id}")

    def terminate_instance(self, instance_id: str) -> None:
        """Alias for CloudProvider interface compatibility."""
        self.delete_instance(instance_id)
