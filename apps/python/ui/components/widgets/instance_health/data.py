from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

import streamlit as st
from streamlit.logger import get_logger

from ui.components.widgets.disk_used.data import CRITICAL_PERCENT, WARNING_PERCENT
from ui.services.cache_service import get_cached_privx_client
from ui.utils.privx_time import parse_privx_time

logger = get_logger(__name__)

RED = "🔴 Red"
YELLOW = "🟡 Yellow"
GREEN = "🟢 Green"
_SEVERITY_ORDER = (RED, YELLOW, GREEN)

_PRIVX_SERVICE = "MICROSERVICE"  # other types are clients: CARRIER, EXTENDER, ICAP (web proxy)
_REPORT_TIMEOUT = timedelta(minutes=10)
_RECENT_START = timedelta(hours=24)
_FREE_DISK_KEY = "Free disk space for "
_PERCENT_RE = re.compile(r"\((\d+(?:\.\d+)?)\s*%\)")


@st.cache_data(ttl=60, show_spinner=False)
def fetch_data() -> dict[str, Any]:
    """Current health per host, from the component statuses in the PrivX API."""
    try:
        response = get_cached_privx_client().get_privx_components_status()
        if response.status == HTTPStatus.FORBIDDEN:
            logger.error("instance_health.fetch_data: PrivX returned 403")
            return {
                "error": "PrivX denied access to the component status (403). "
                "The role of the Reporter API client is missing a permission."
            }
        if not response.ok:
            logger.error("instance_health.fetch_data: PrivX returned %s", response.status)
            return {"error": f"Instance health could not be loaded. PrivX returned status {response.status}."}

        now = datetime.now(UTC)
        rows = _health_rows(response.data, now)
    except (Exception, SystemExit):  # the PrivX client exits when it cannot connect
        logger.exception("instance_health.fetch_data failed")
        return {"error": "Instance health could not be loaded. Check server logs for details."}

    return {"rows": rows, "updated_at": now.strftime("%Y-%m-%d %H:%M:%S UTC")}


def _health_rows(hosts: dict[str, list[dict[str, Any]]], now: datetime) -> list[dict[str, Any]]:
    """Return one row per host, worst status first."""
    rows = [_health_row(host, components, now) for host, components in hosts.items()]
    return sorted(rows, key=lambda row: (_SEVERITY_ORDER.index(row["Status"]), row["Host"]))


def _health_row(host: str, components: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    problems: list[tuple[str, str]] = []  # (status, reason)
    not_running: dict[str, list[str]] = {RED: [], YELLOW: []}
    silent: dict[str, list[str]] = {RED: [], YELLOW: []}
    restarted: list[str] = []
    versions: set[str] = set()
    reported: list[datetime] = []
    disk_used: list[float] = []

    for component in components:
        status = component.get("status") or {}
        name = component.get("component_name") or "unnamed"
        is_service = component.get("component_type") == _PRIVX_SERVICE
        down_status = RED if is_service else YELLOW

        if status.get("status") != "RUNNING":
            not_running[down_status].append(f"{name} ({status.get('status') or 'no status'})")

        created = parse_privx_time(component.get("created"))
        if created:
            reported.append(created)
        if created is None or now - created > _REPORT_TIMEOUT:
            silent[down_status].append(name)

        started = parse_privx_time(status.get("start_time"))
        if is_service and started and now - started < _RECENT_START:
            restarted.append(name)

        if status.get("version"):
            versions.add(status["version"].split(" ")[0])  # without the commit hash
        disk_used.extend(_disk_used_percentages(status))

    for level in (RED, YELLOW):
        if not_running[level]:
            problems.append((level, f"Not running: {', '.join(sorted(not_running[level]))}"))
        if silent[level]:
            problems.append((level, f"Not reported for 10 minutes: {', '.join(sorted(silent[level]))}"))

    max_disk_used = max(disk_used, default=None)
    if max_disk_used is not None and max_disk_used >= WARNING_PERCENT:
        problems.append((RED if max_disk_used >= CRITICAL_PERCENT else YELLOW, f"Disk {max_disk_used:g}% used"))
    if restarted:
        problems.append((YELLOW, f"Started in the last 24 hours: {', '.join(sorted(restarted))}"))

    problems.sort(key=lambda problem: _SEVERITY_ORDER.index(problem[0]))
    return {
        "Status": problems[0][0] if problems else GREEN,
        "Host": host,
        "Reason": "; ".join(reason for _, reason in problems) or "All components running",
        "Disk used": "-" if max_disk_used is None else f"{max_disk_used:g}%",
        "Version": ", ".join(sorted(versions)) or "-",
        "Last seen (UTC)": max(reported).strftime("%Y-%m-%d %H:%M:%S") if reported else "-",
    }


def _disk_used_percentages(status: dict[str, Any]) -> list[float]:
    """Used space per path, from details such as `Free disk space for /`: `9.2 GB (29 %)`."""
    used = []
    for detail in status.get("status_details") or []:
        if detail.get("k", "").startswith(_FREE_DISK_KEY):
            match = _PERCENT_RE.search(detail.get("v", ""))
            if match:
                used.append(100 - float(match.group(1)))
    return used
