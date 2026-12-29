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
    """Top users by synced connection count within the window."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    start = now - length

    result: dict[str, Any] = {"window": window, "rows": []}

    data = ConnectionTable.c.data
    principal = data["user_data"]["principal"].astext
    user_key = func.coalesce(data["user"].astext, principal, "(no user)")
    user_name = func.max(data["user_data"]["full_name"].astext)
    user_principal = func.max(principal)
    stmt = (
        select(
            user_name.label("name"),
            user_principal.label("principal"),
            func.count().label("connections"),
        )
        .where(ConnectionTable.c.timestamp >= start, ConnectionTable.c.timestamp <= now)
        .group_by(user_key)
        .order_by(func.count().desc(), user_principal)
        .limit(TOP_N)
    )

    try:
        with use_database("data").engine.connect() as sql_connection:
            rows = sql_connection.execute(stmt).all()
    except Exception:
        logger.exception("top_users.fetch_data failed window=%s", window)
        result["error"] = "Connection data could not be loaded. Check server logs for details."
        return result

    result["rows"] = [
        {"User": r.principal or r.name or "(no user)", "Name": r.name or "-", "Connections": int(r.connections)}
        for r in rows
    ]
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result
