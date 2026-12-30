from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

import streamlit as st
from streamlit.logger import get_logger

from ui.services.cache_service import get_cached_privx_client
from ui.utils.privx_time import parse_privx_time

logger = get_logger(__name__)

STATUS_VALID = "VALID"
STALE_HOURS = 13  # PrivX refreshes online licenses every 6 hours


@st.cache_data(ttl=60, show_spinner=False)
def fetch_data() -> dict[str, Any]:
    """Current license state from the PrivX API, limited to the fields that are shown."""
    try:
        response = get_cached_privx_client().get_license()
        if response.status == HTTPStatus.FORBIDDEN:
            logger.error("license.fetch_data: PrivX returned 403")
            return {
                "error": "PrivX denied access to the license (403). "
                "Add the permission `licenses-manage` to the role of the Reporter API client."
            }
        if not response.ok:
            logger.error("license.fetch_data: PrivX returned %s", response.status)
            return {"error": f"License could not be loaded. PrivX returned status {response.status}."}

        now = datetime.now(UTC)
        fields = _license_fields(response.data, now)
    except (Exception, SystemExit):  # the PrivX client exits when it cannot connect
        logger.exception("license.fetch_data failed")
        return {"error": "License could not be loaded. Check server logs for details."}

    return {**fields, "updated_at": now.strftime("%Y-%m-%d %H:%M:%S UTC")}


def _license_fields(license_data: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Pick the fields to show. The license code, serial number and customer must never be returned (or cached)."""
    expiry = parse_privx_time(license_data.get("expiry_date"))
    refreshed = parse_privx_time(license_data.get("last_refreshed_date"))
    offline = bool(license_data.get("isoffline"))
    return {
        "status": license_data.get("license_status") or "-",
        "message": license_data.get("license_message") or "",
        "expires": expiry.strftime("%Y-%m-%d") if expiry else "-",
        "days_left": (expiry - now).days if expiry else None,
        "users": _usage(license_data.get("users_in_use"), license_data.get("max_users")),
        "hosts": _usage(license_data.get("hosts_in_use"), license_data.get("max_hosts")),
        "last_refresh": refreshed.strftime("%Y-%m-%d %H:%M") if refreshed else "-",
        "offline": offline,
        # Offline licenses are never refreshed.
        "stale": not offline and (refreshed is None or now - refreshed > timedelta(hours=STALE_HOURS)),
    }


def _usage(in_use: int | None, limit: int | None) -> str:
    used = "-" if in_use is None else str(in_use)
    if limit is None:
        return used
    return f"{used} / {'unlimited' if limit == -1 else limit}"
