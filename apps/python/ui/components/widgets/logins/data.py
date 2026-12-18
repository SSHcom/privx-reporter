from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.login_summary import LoginSummaryTable
from lib.database.sync.login_summary import BUCKET_HOURS, QUARTER_MINUTES
from sqlalchemy import BigInteger, Integer, Interval, Text, cast, column, func, literal, select, true
from sqlalchemy.dialects.postgresql import JSONB
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS, _floor

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

PEOPLE = "People"
API_CLIENTS = "API clients"

_KIND_COLUMNS = {PEOPLE: LoginSummaryTable.c.people, API_CLIENTS: LoginSummaryTable.c.api_clients}
_QUARTER = timedelta(minutes=QUARTER_MINUTES)


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Count synced logins per kind and time bucket, and unique users per kind, within the window."""
    length, bucket = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    bucket = max(bucket, _QUARTER)  # logins are stored per quarter
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC
    # The quarter that contains the window start is included in full.
    start = _floor(now - length, _QUARTER)

    result: dict[str, Any] = {"window": window, "bucket_seconds": int(bucket.total_seconds())}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result.update(_query_logins(sql_connection, start, bucket))
    except Exception:
        logger.exception("logins.fetch_data failed window=%s", window)
        result["error"] = "Login data could not be loaded. Check server logs for details."
        return result

    result["first_bucket"] = _floor(start, bucket)
    result["last_bucket"] = _floor(now, bucket)
    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_logins(sql_connection: Connection, start: datetime, bucket: timedelta) -> dict[str, Any]:
    """Expand the {user_id: {quarter: login_count}} columns from start (a quarter boundary) onwards."""
    table = LoginSummaryTable
    rows: list[dict[str, Any]] = []
    unique: dict[str, int] = {}

    for kind, kind_column in _KIND_COLUMNS.items():
        users = func.jsonb_each(kind_column).table_valued(column("key", Text), column("value", JSONB)).lateral("users")
        quarters = (
            func.jsonb_each_text(users.c.value)
            .table_valued(column("key", Text), column("value", Text))
            .lateral("quarters")
        )
        # Quarter "1" starts at the row timestamp.
        quarter_start = table.c.timestamp + (cast(quarters.c.key, Integer) - 1) * literal(_QUARTER, Interval)
        logins = (
            select(
                func.date_bin(literal(bucket, Interval), quarter_start, datetime(1970, 1, 1)).label("bucket"),
                users.c.key.label("user_id"),
                cast(quarters.c.value, BigInteger).label("count"),
            )
            .select_from(table.join(users, true()).join(quarters, true()))
            .where(table.c.timestamp > start - timedelta(hours=BUCKET_HOURS), quarter_start >= start)
            .subquery()
        )

        counts = select(logins.c.bucket, func.sum(logins.c.count).label("total")).group_by(logins.c.bucket)
        rows += [
            {"bucket": row.bucket, "kind": kind, "count": int(row.total)} for row in sql_connection.execute(counts)
        ]
        unique[kind] = sql_connection.execute(select(func.count(logins.c.user_id.distinct()))).scalar_one()

    return {"rows": rows, "unique": unique}
