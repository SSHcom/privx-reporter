from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.connection import ConnectionTable
from sqlalchemy import Interval, func, literal, select
from streamlit.logger import get_logger

logger = get_logger(__name__)

# window label -> (window length, bucket size)
WINDOWS: dict[str, tuple[timedelta, timedelta]] = {
    "1 hour": (timedelta(hours=1), timedelta(minutes=5)),
    "6 hours": (timedelta(hours=6), timedelta(minutes=30)),
    "24 hours": (timedelta(hours=24), timedelta(hours=1)),
    "1 week": (timedelta(days=7), timedelta(days=1)),
    "1 month": (timedelta(days=30), timedelta(days=1)),
}
DEFAULT_WINDOW = "24 hours"


def _floor(moment: datetime, bucket: timedelta) -> datetime:
    """Floor a datetime to a bucket boundary, matching Postgres date_bin with an epoch origin."""
    epoch = datetime(1970, 1, 1)
    return epoch + ((moment - epoch) // bucket) * bucket


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Count synced connections per type and time bucket within the window."""
    length, bucket = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    start = now - length

    result: dict[str, Any] = {"window": window, "bucket_seconds": int(bucket.total_seconds()), "rows": []}

    conn_type = func.upper(func.coalesce(func.nullif(func.trim(ConnectionTable.c.data["type"].astext), ""), "Unknown"))
    bucket_expr = func.date_bin(literal(bucket, Interval), ConnectionTable.c.timestamp, datetime(1970, 1, 1))
    stmt = (
        select(bucket_expr.label("bucket"), conn_type.label("type"), func.count().label("count"))
        .where(ConnectionTable.c.timestamp >= start, ConnectionTable.c.timestamp <= now)
        .group_by("bucket", "type")
        .order_by("bucket")
    )

    try:
        with use_database("data").engine.connect() as sql_connection:
            rows = sql_connection.execute(stmt).all()
    except Exception:
        logger.exception("connections_by_type.fetch_data failed window=%s", window)
        result["error"] = "Connection data could not be loaded. Check server logs for details."
        return result

    result["rows"] = [{"bucket": r.bucket, "type": r.type, "count": int(r.count)} for r in rows]
    result["first_bucket"] = _floor(start, bucket)
    result["last_bucket"] = _floor(now, bucket)
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result
