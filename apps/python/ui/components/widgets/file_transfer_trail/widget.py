from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as trail_data


def render(window: str) -> None:
    """Show the latest file transfer events for the window."""
    st.subheader(f"Top {trail_data.TOP_N} file transfer trail")
    st.caption("Source: Synced DB (requires Sync Server). Latest events first.")

    data = trail_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if not data["rows"]:
        st.info("No file transfers found in the selected window.")
        return

    st.dataframe(pd.DataFrame(data["rows"]), hide_index=True, width="stretch")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
