from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import Text, case, func, select
from sqlalchemy.dialects.postgresql import ARRAY, aggregate_order_by
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS
from ui.db.event_sync_queries import SYNC_OVERVIEW_ALERT_EVENT_CODES

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement

logger = get_logger(__name__)

MAX_ROWS = 200
_SEVERITIES = {"1": "Alert", "2": "Critical"}
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Synced alert events within the window, one row per server, event and subject."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {"window": window}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["rows"], result["total"] = _query_alerts(sql_connection, now - length, now)
    except Exception:
        logger.exception("critical_alerts.fetch_data failed window=%s", window)
        result["error"] = "Critical alerts could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_alerts(
    sql_connection: Connection, start: datetime, end: datetime, limit: int = MAX_ROWS
) -> tuple[list[dict[str, Any]], int]:
    """Return the grouped alerts (at most `limit`) and the total number of groups."""
    table = AuditEventTable

    def field(name: str) -> ColumnElement[str]:
        return func.nullif(table.c.data["message"][name].astext, "")

    # Events have different fields, so subject and detail use the first one that is present.
    subject = case(
        (table.c.event_id == "1301", field("path")),
        else_=func.coalesce(field("hostID"), field("connectionID"), field("username")),
    )
    text = func.nullif(func.concat_ws(": ", field("message"), field("error")), "")
    detail = case(
        (table.c.event_id == "1301", field("used") + " used"),
        (
            (table.c.event_id == "1") & field("subject").is_not(None),
            func.concat_ws(" ", text, "subject=" + field("subject"), "expired " + field("notAfter")),
        ),
        else_=func.coalesce(text, "from " + field("remoteAddress")),
    )
    events = (
        select(
            table.c.timestamp,
            table.c.event_id,
            table.c.event_name,
            field("instanceName").label("server"),
            field("severity").label("severity"),
            subject.label("subject"),
            detail.label("detail"),
            # Events without a subject are grouped by their text instead.
            func.coalesce(subject, text).label("group_key"),
        )
        .where(
            table.c.event_id.in_([str(code) for code in sorted(SYNC_OVERVIEW_ALERT_EVENT_CODES)]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .subquery()
    )

    def latest(column: ColumnElement[str]) -> ColumnElement[str]:
        return func.array_agg(aggregate_order_by(column, events.c.timestamp.desc()), type_=ARRAY(Text))[1]

    last = func.max(events.c.timestamp)
    severity = latest(events.c.severity)
    stmt = (
        select(
            last.label("last"),
            severity.label("severity"),
            events.c.server,
            events.c.event_id,
            func.max(events.c.event_name).label("event_name"),
            func.max(events.c.subject).label("subject"),
            latest(events.c.detail).label("detail"),
            func.count().label("times"),
            func.min(events.c.timestamp).label("first"),
            func.count().over().label("total"),
        )
        .group_by(events.c.server, events.c.event_id, events.c.group_key)
        .order_by(severity, last.desc())
        .limit(limit)
    )
    rows = sql_connection.execute(stmt).all()
    alerts = [
        {
            "Last (UTC)": row.last.strftime(_TIME_FORMAT),
            "Severity": _SEVERITIES.get(row.severity, row.severity or "-"),
            "Server": row.server or "-",
            "Event": f"{row.event_name} ({row.event_id})",
            "Subject": row.subject or "-",
            "Detail": row.detail or "-",
            "Times": int(row.times),
            "First (UTC)": row.first.strftime(_TIME_FORMAT),
        }
        for row in rows
    ]
    return alerts, int(rows[0].total) if rows else 0
