# Not shown in any dashboard view at the moment. Kept for possible later use.
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from . import data as mode_data


def render(window: str) -> None:
    st.subheader("Connection mode")
    st.caption("Source: Synced DB (requires Sync Server)")

    data = mode_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    rows = data["rows"]
    if not rows:
        st.info("No connections found in the selected window.")
        return

    frame = pd.DataFrame(rows)
    chart = (
        alt.Chart(frame)
        .mark_arc()
        .encode(
            theta=alt.Theta("count:Q"),
            color=alt.Color("mode:N", legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["mode:N", "count:Q"],
        )
        .properties(height=320)
    )
    st.altair_chart(chart, width="stretch")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
