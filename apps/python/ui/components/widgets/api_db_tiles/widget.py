# Not shown in any dashboard view at the moment. Kept for possible later use.
from __future__ import annotations

import streamlit as st

from ui.components.widgets.event_counts import data as event_counts_data

API_SESSION_STARTED = 2306
DB_SESSION_STARTED = 2000
EVENT_CODES = (API_SESSION_STARTED, DB_SESSION_STARTED)


def render(window: str) -> None:
    """Show the number of started API proxy and database sessions for the window."""
    st.subheader("API and database sessions")
    st.caption("Source: Synced DB (requires Sync Server). Counts session start events.")

    data = event_counts_data.fetch_data(window, EVENT_CODES)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    api_column, db_column = st.columns(2)
    api_column.metric("API", data["totals"][API_SESSION_STARTED])
    db_column.metric("DB", data["totals"][DB_SESSION_STARTED])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
