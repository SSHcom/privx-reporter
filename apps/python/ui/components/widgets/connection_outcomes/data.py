from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.sync.audit_event import AuditEventTable
from sqlalchemy import case, func, select
from streamlit.logger import get_logger

from ui.components.widgets.connections_by_type.data import DEFAULT_WINDOW, WINDOWS

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

logger = get_logger(__name__)

AUTHENTICATED = "Authenticated"
CLOSED = "Closed"
TERMINATED = "Terminated"
FAILED_SSH_MITM = "Failed (SSH-MITM)"
FAILED_OTHER = "Failed (other)"
OUTCOMES = (AUTHENTICATED, CLOSED, TERMINATED, FAILED_SSH_MITM, FAILED_OTHER)

EVENT_CODES = (301, 303, 304, 900)


@st.cache_data(ttl=30, show_spinner=False)
def fetch_data(window: str = DEFAULT_WINDOW) -> dict[str, Any]:
    """Count synced connection events per outcome within the window."""
    length, _ = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    now = datetime.now(UTC).replace(tzinfo=None)  # timestamp column is naive UTC

    result: dict[str, Any] = {"window": window}

    try:
        with use_database("data").engine.connect() as sql_connection:
            result["totals"] = _query_outcomes(sql_connection, now - length, now)
    except Exception:
        logger.exception("connection_outcomes.fetch_data failed window=%s", window)
        result["error"] = "Connection event data could not be loaded. Check server logs for details."
        return result

    result["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return result


def _query_outcomes(sql_connection: Connection, start: datetime, end: datetime) -> dict[str, int]:
    table = AuditEventTable
    # SSH-MITM failures are counted apart: scanners and unreachable hosts can outnumber all other events.
    outcome = case(
        (table.c.event_id == "301", AUTHENTICATED),
        (table.c.event_id == "303", CLOSED),
        (table.c.event_id == "900", TERMINATED),
        (table.c.data["service_name"].astext == "SSH-MITM", FAILED_SSH_MITM),
        else_=FAILED_OTHER,
    )
    stmt = (
        select(outcome.label("outcome"), func.count().label("count"))
        .where(
            table.c.event_id.in_([str(code) for code in EVENT_CODES]),
            table.c.timestamp >= start,
            table.c.timestamp <= end,
        )
        .group_by("outcome")
    )
    totals = dict.fromkeys(OUTCOMES, 0)
    totals.update({row.outcome: int(row.count) for row in sql_connection.execute(stmt)})
    return totals
