from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import select
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

TOP_N = 10
EVENT_STATUSES: dict[int, str] = {
    320: "Uploaded",
    321: "Downloaded",
    322: "Upload rejected",
    323: "Download rejected",
    342: "Upload blocked (ICAP)",
    343: "Download blocked (ICAP)",
}


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Latest synced file transfer events within the window, newest first."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {"window": window}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["rows"] = _query_transfers(sql_connection, now - length, now)
    except Exception:
        logger.exception("file_transfer_trail.fetch_data failed window=%s", window)
        result["error"] = "File transfers could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_transfers(
    sql_connection: Connection, start: datetime, end: datetime, limit: int = TOP_N
) -> list[dict[str, Any]]:
    table = AuditEventTable
    message = table.c.data["message"]
    stmt = (
        select(
            table.c.timestamp,
            table.c.event_id,
            message["username"].astext.label("username"),
            message["path"].astext.label("path"),
            message["targetUsername"].astext.label("account"),
            message["hostAddress"].astext.label("host"),
        )
        .where(
            table.c.event_id.in_([str(code) for code in EVENT_STATUSES]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .order_by(table.c.timestamp.desc())
        .limit(limit)
    )
    return [
        {
            "Time (UTC)": row.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "Who": row.username or "-",
            "File name": row.path or "-",
            "Target account@Host": f"{row.account or '-'}@{row.host or '-'}",
            "Status": EVENT_STATUSES[int(row.event_id)],
        }
        for row in sql_connection.execute(stmt)
    ]
