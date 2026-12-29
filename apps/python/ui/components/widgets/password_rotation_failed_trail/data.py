from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import func, select
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

TOP_N = 10
EVENT_CODES = (1706,)


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Latest synced password rotation failures within the window, newest first."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {"window": window}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["rows"] = _query_failures(sql_connection, now - length, now)
    except Exception:
        logger.exception("password_rotation_failed_trail.fetch_data failed window=%s", window)
        result["error"] = "Password rotation failures could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_failures(
    sql_connection: Connection, start: datetime, end: datetime, limit: int = TOP_N
) -> list[dict[str, Any]]:
    table = AuditEventTable
    message = table.c.data["message"]
    # Host accounts have principal and hostID. Directory accounts have account-username and a target domain.
    stmt = (
        select(
            table.c.timestamp,
            func.coalesce(message["principal"].astext, message["account-username"].astext).label("account"),
            func.coalesce(message["hostID"].astext, message["target-domain-name"].astext).label("target"),
            message["error"].astext.label("error"),
        )
        .where(
            table.c.event_id.in_([str(code) for code in EVENT_CODES]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .order_by(table.c.timestamp.desc())
        .limit(limit)
    )
    return [
        {
            "Time (UTC)": row.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "Account": f"{row.account or '-'} ({row.target})" if row.target else row.account or "-",
            "Status": f"Failed: {row.error}" if row.error else "Failed",
        }
        for row in sql_connection.execute(stmt)
    ]
