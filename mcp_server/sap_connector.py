"""Optional read-only connector to a live SAP OData service (ECC/S4HANA).

Mirrors C16's "read-only by default" posture: this module has no write,
update, or delete path at all - not gated by a flag, simply not implemented.
It is inactive unless SAP_ODATA_BASE_URL is set in the environment.
"""
from __future__ import annotations

import os

import requests

_TIMEOUT_SECONDS = 15


def is_configured() -> bool:
    return bool(os.environ.get("SAP_ODATA_BASE_URL"))


def read_only_query(entity_set: str, filter_expr: str | None = None) -> dict:
    base_url = os.environ.get("SAP_ODATA_BASE_URL")
    if not base_url:
        return {
            "configured": False,
            "message": (
                "No live SAP system is configured. Set SAP_ODATA_BASE_URL "
                "(and SAP_ODATA_USER / SAP_ODATA_PASSWORD) to enable "
                "read-only OData queries against a real ECC/S4HANA system."
            ),
        }

    user = os.environ.get("SAP_ODATA_USER")
    password = os.environ.get("SAP_ODATA_PASSWORD")

    url = f"{base_url.rstrip('/')}/{entity_set.lstrip('/')}"
    params = {"$format": "json"}
    if filter_expr:
        params["$filter"] = filter_expr

    try:
        response = requests.get(
            url,
            params=params,
            auth=(user, password) if user else None,
            headers={"Accept": "application/json"},
            timeout=_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return {"configured": True, "status_code": response.status_code, "data": response.json()}
    except requests.RequestException as exc:
        return {"configured": True, "error": str(exc)}
