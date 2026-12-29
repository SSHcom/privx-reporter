from __future__ import annotations

import streamlit as st

from . import data as outcomes_data


def render(window: str) -> None:
    """Show the number of connection events per outcome for the window."""
    st.subheader("Connections – Authenticated, failed and closed")
    st.caption("Source: Synced DB (requires Sync Server). Counts audit events, not unique connections.")

    data = outcomes_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    outcomes = outcomes_data.OUTCOMES
    for column, outcome in zip(st.columns(len(outcomes)), outcomes, strict=True):
        column.metric(outcome, data["totals"][outcome])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
