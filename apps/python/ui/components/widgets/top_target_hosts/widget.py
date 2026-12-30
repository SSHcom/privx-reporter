from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as hosts_data


def render(window: str) -> None:
    st.subheader("Top target hosts")
    st.caption("Source: Synced DB (requires Sync Server)")

    data = hosts_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if not data["rows"]:
        st.info("No connections found in the selected window.")
        return

    st.dataframe(pd.DataFrame(data["rows"]), hide_index=True, width="stretch")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
