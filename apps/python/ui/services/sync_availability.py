"""Tell dashboard widgets whether the data they need is being synced."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import streamlit as st
from lib.clients.postgresql import use_database
from lib.database.models.admin.audit_event_sync_table import AuditEventSyncTable
from lib.service.env_source import getEnv
from sqlalchemy import select

if TYPE_CHECKING:
    from collections.abc import Iterable


@st.cache_data(ttl=30, show_spinner=False)
def _snapshot() -> dict[str, Any]:
    """Configured sync sources and enabled audit event codes (cached to avoid querying on every rerun)."""
    sources = {source.strip() for source in getEnv("SYNC_SOURCES", "").split(",") if source.strip()}
    event_codes: set[int] = set()
    if "audit" in sources:
        admin_db = use_database("admin")
        rows = admin_db.connection.execute(
            select(AuditEventSyncTable.c.code).where(AuditEventSyncTable.c.enabled.is_(True))
        ).fetchall()
        event_codes = {int(row[0]) for row in rows}
    return {"sources": sources, "event_codes": event_codes}


def connections_synced() -> bool:
    """True when 'connection' is one of the configured SYNC_SOURCES."""
    return "connection" in _snapshot()["sources"]


def logins_synced() -> bool:
    """True when 'login' is one of the configured SYNC_SOURCES."""
    return "login" in _snapshot()["sources"]


def missing_event_codes(codes: Iterable[int]) -> list[int]:
    """Audit event codes in `codes` that are not synced (all of them if 'audit' is not a sync source)."""
    enabled = _snapshot()["event_codes"]
    return [code for code in sorted(set(codes)) if code not in enabled]


def show_placeholder(title: str | None, reason: str) -> None:
    """Render an info box in place of a widget that has no data to show."""
    if title:
        st.subheader(title)
    st.info(reason)


def connections_placeholder(title: str | None) -> None:
    show_placeholder(
        title,
        "Not available. Enable by adding 'connection' to Sync Sources in App Config.",
    )


def logins_placeholder(title: str | None) -> None:
    show_placeholder(
        title,
        "Not available. Enable by adding 'login' to Sync Sources in App Config.",
    )


def events_placeholder(title: str | None, missing: Iterable[int]) -> None:
    codes = ", ".join(str(code) for code in missing)
    show_placeholder(
        title,
        f"Not available: audit event codes {codes} are not synced. "
        "Add 'audit' to SYNC_SOURCES and enable the codes in the audit event sync list.",
    )
