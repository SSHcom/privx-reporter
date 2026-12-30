# Only used by api_db_tiles and file_transfers, which are not shown in any dashboard view at the moment.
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


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str, codes: tuple[int, ...]) -> dict[str, Any]:
    """Count synced audit events per code within the window."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {"window": window}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["totals"] = _query_counts(sql_connection, codes, now - length, now)
    except Exception:
        logger.exception("event_counts.fetch_data failed window=%s codes=%s", window, codes)
        result["error"] = "Audit event data could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_counts(sql_connection: Connection, codes: tuple[int, ...], start: datetime, end: datetime) -> dict[int, int]:
    table = AuditEventTable
    stmt = (
        select(table.c.event_id, func.count().label("count"))
        .where(
            table.c.event_id.in_([str(code) for code in codes]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .group_by(table.c.event_id)
    )
    totals = dict.fromkeys(codes, 0)
    totals.update({int(row.event_id): int(row.count) for row in sql_connection.execute(stmt)})
    return totals
