from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as alerts_data


def render(window: str, missing_codes: list[int]) -> None:
    """Show Alert and Critical events for the window, and which event codes are not synced."""
    st.subheader("Critical alerts")
    st.caption("Source: Synced DB (requires Sync Server). One row per server, event and subject.")

    if missing_codes:
        codes = ", ".join(str(code) for code in missing_codes)
        st.caption(f"Incomplete: audit event codes {codes} are not synced. Enable them in App Config.")

    data = alerts_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if not data["rows"]:
        st.info("No synced alerts found in the selected window.")
        return

    st.dataframe(pd.DataFrame(data["rows"]), hide_index=True, width="stretch")
    if data["total"] > len(data["rows"]):
        st.caption(f"Showing {len(data['rows'])} of {data['total']} rows.")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
