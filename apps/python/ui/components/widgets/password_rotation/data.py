from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import Interval, func, literal, select
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS, _floor

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

FAILED = "Failed"
SUCCEEDED = "Succeeded"
EVENT_RESULTS: dict[int, str] = {1706: FAILED, 1707: SUCCEEDED}


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Count synced password rotation events per result and time bucket within the window."""
    length, bucket = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    start = now - length

    result: dict[str, Any] = {"window": window, "bucket_seconds": int(bucket.total_seconds()), "rows": []}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["rows"] = _query_rotations(sql_connection, start, now, bucket)
    except Exception:
        logger.exception("password_rotation.fetch_data failed window=%s", window)
        result["error"] = "Password rotation data could not be loaded. Check server logs for details."
        return result

    result["first_bucket"] = _floor(start, bucket)
    result["last_bucket"] = _floor(now, bucket)
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_rotations(
    sql_connection: Connection, start: datetime, end: datetime, bucket: timedelta
) -> list[dict[str, Any]]:
    table = AuditEventTable
    bucket_expr = func.date_bin(literal(bucket, Interval), table.c.timestamp, datetime(1970, 1, 1))
    stmt = (
        select(bucket_expr.label("bucket"), table.c.event_id, func.count().label("count"))
        .where(
            table.c.event_id.in_([str(code) for code in EVENT_RESULTS]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .group_by("bucket", table.c.event_id)
        .order_by("bucket", table.c.event_id)
    )
    return [
        {"bucket": row.bucket, "result": EVENT_RESULTS[int(row.event_id)], "count": int(row.count)}
        for row in sql_connection.execute(stmt)
    ]
