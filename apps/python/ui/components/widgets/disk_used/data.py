from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from streamlit.logger import get_logger

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

EVENT_CODES = (1301,)  # Disk-full, logged hourly per path while usage is above PrivX's own alert level
WARNING_PERCENT = 80
CRITICAL_PERCENT = 95
_LOOKBACK = timedelta(hours=3)


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data() -> dict[str, Any]:
    """Latest synced disk reading per server and path from the last 3 hours."""
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["rows"] = _query_disk_used(sql_connection, now - _LOOKBACK, now)
    except Exception:
        logger.exception("disk_used.fetch_data failed")
        result["error"] = "Disk usage could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_disk_used(sql_connection: Connection, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Return the latest reading per server and path, highest usage first."""
    table = AuditEventTable
    message = table.c.data["message"]
    server = message["instanceName"].astext
    path = message["path"].astext
    stmt = (
        select(table.c.timestamp, server.label("server"), path.label("path"), message["used"].astext.label("used"))
        .ext(distinct_on(server, path))
        .where(
            table.c.event_id.in_([str(code) for code in EVENT_CODES]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .order_by(server, path, table.c.timestamp.desc())
    )
    readings = [(row, _parse_percent(row.used)) for row in sql_connection.execute(stmt)]
    readings.sort(key=lambda reading: -1 if reading[1] is None else reading[1], reverse=True)
    return [
        {
            "Status": _status(percent),
            "Server": row.server or "-",
            "Path": row.path or "-",
            "Used": row.used or "-",
            "Reading (UTC)": row.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        }
        for row, percent in readings
    ]


def _parse_percent(used: str | None) -> float | None:
    try:
        return float((used or "").replace("%", ""))
    except ValueError:
        return None


def _status(percent: float | None) -> str:
    if percent is None:
        return "Unknown"
    if percent >= CRITICAL_PERCENT:
        return "Critical"
    if percent >= WARNING_PERCENT:
        return "Warning"
    return "OK"
