"""Small server-side client for ResellerClub's domain availability API."""

from __future__ import annotations

import httpx

from blockhost_backend.config.config_manager import get_settings


class ResellerClubError(RuntimeError):
    pass


DEFAULT_TLDS = (
    "com", "net", "org", "co", "io", "ai", "app", "dev", "in", "co.in",
    "xyz", "online", "site", "tech", "store", "cloud", "me", "info", "biz", "us",
)


def check_domain_availability(domain: str) -> dict:
    """Check one fully-qualified domain, preserving the legacy response shape."""
    label, tld = domain.rsplit(".", 1)
    return check_domain_suggestions(label, (tld,))["results"][0]


def check_domain_suggestions(name: str, tlds: tuple[str, ...] = DEFAULT_TLDS) -> dict:
    settings = get_settings()
    api_key = settings.resellerclub_api_key.strip()
    user_id = settings.resellerclub_user_id.strip()
    environment = settings.resellerclub_environment.strip().lower()
    if not api_key or not user_id:
        raise ResellerClubError("Domain search is not configured. Add ResellerClub API credentials.")
    if environment not in {"sandbox", "live"}:
        raise ResellerClubError("RESELLERCLUB_ENVIRONMENT must be sandbox or live.")

    requested = tuple(f"{name}.{tld}" for tld in tlds)
    base_url = (
        "https://api.sandbox.resellerclub.com/v2"
        if environment == "sandbox"
        else "https://api.resellerclub.com/v2"
    )
    try:
        response = httpx.get(
            f"{base_url}/domains/available",
            params=[("domainName", name), *(('tlds', tld) for tld in tlds)],
            headers={
                "Authorization": f"ApiKey {api_key}",
                "X-User-Id": user_id,
                "Accept": "application/json",
            },
            timeout=8.0,
        )
    except httpx.TimeoutException as exc:
        raise ResellerClubError("ResellerClub domain search timed out. Try again.") from exc
    except httpx.HTTPError as exc:
        raise ResellerClubError("Could not reach the domain registrar.") from exc

    if response.status_code in (401, 403):
        raise ResellerClubError("ResellerClub rejected the configured credentials or API access.")
    if response.status_code >= 400:
        raise ResellerClubError("ResellerClub could not complete the domain search.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ResellerClubError("ResellerClub returned an invalid search response.") from exc

    entries = payload.get("domains", []) if isinstance(payload, dict) else []
    matches = {
        str(entry.get("domainName", "")).lower(): entry
        for entry in entries
        if str(entry.get("domainName", "")).lower() in set(requested)
    }
    results = []
    for domain in requested:
        match = matches.get(domain)
        status = str(match.get("status", "unknown")).lower() if match else "unknown"
        results.append({
            "domain": domain,
            "available": status in {"available", "success"},
            "status": status,
            "premium": bool(match.get("premium", False)) if match else False,
            "environment": environment,
            "can_purchase": False,
            "purchase_message": "Domain checkout is not enabled yet.",
        })
    return {"name": name, "results": results}
