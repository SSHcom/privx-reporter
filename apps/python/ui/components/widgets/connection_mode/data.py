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


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Count synced connections per connection mode within the window."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    start = now - length

    result: dict[str, Any] = {"window": window, "rows": []}

    mode = func.upper(func.coalesce(func.nullif(func.trim(ConnectionTable.c.data["mode"].astext), ""), "Unknown"))
    stmt = (
        select(mode.label("mode"), func.count().label("count"))
        .where(ConnectionTable.c.timestamp >= start, ConnectionTable.c.timestamp <= now)
        .group_by("mode")
        .order_by(func.count().desc())
    )

    try:
        with use_database("data").engine.connect() as sql_connection:
            rows = sql_connection.execute(stmt).all()
    except Exception:
        logger.exception("connection_mode.fetch_data failed window=%s", window)
        result["error"] = "Connection data could not be loaded. Check server logs for details."
        return result

    result["rows"] = [{"mode": r.mode, "count": int(r.count)} for r in rows]
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result
