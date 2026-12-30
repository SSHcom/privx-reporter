from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.connection import ConnectionTable
from sqlalchemy import func, select
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS

logger = get_logger(__name__)

TOP_N = 10


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Top target hosts by synced connection count within the window."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    start = now - length

    result: dict[str, Any] = {"window": window, "rows": []}

    data = ConnectionTable.c.data
    host_id = func.coalesce(data["target_host"]["id"].astext, data["target_host_address"].astext, "Unknown")
    host_name = func.max(data["target_host"]["common_name"].astext)
    host_address = func.max(data["target_host_address"].astext)
    stmt = (
        select(
            host_name.label("host"),
            host_address.label("address"),
            func.count().label("connections"),
        )
        .where(ConnectionTable.c.timestamp >= start, ConnectionTable.c.timestamp <= now)
        .group_by(host_id)
        .order_by(func.count().desc(), host_name)
        .limit(TOP_N)
    )

    try:
        with use_database("data").engine.connect() as sql_connection:
            rows = sql_connection.execute(stmt).all()
    except Exception:
        logger.exception("top_target_hosts.fetch_data failed window=%s", window)
        result["error"] = "Connection data could not be loaded. Check server logs for details."
        return result

    result["rows"] = [
        {"Host": r.host or "Unknown", "Address": r.address or "-", "Connections": int(r.connections)} for r in rows
    ]
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result
