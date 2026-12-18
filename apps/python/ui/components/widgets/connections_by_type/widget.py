from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as connections_data


def render(window: str) -> None:
    st.subheader("Connections by type")
    st.caption("Source: Synced DB (requires Sync Server)")

    data = connections_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    rows = data["rows"]
    if not rows:
        st.info("No connections found in the selected window.")
        return

    frame = pd.DataFrame(rows)
    frame["bucket"] = pd.to_datetime(frame["bucket"])
    pivot = frame.pivot_table(index="bucket", columns="type", values="count", aggfunc="sum", fill_value=0)
    full_index = pd.date_range(
        data["first_bucket"], data["last_bucket"], freq=pd.Timedelta(seconds=data["bucket_seconds"])
    )
    pivot = pivot.reindex(full_index, fill_value=0)

    st.bar_chart(pivot, stack=True, width="stretch", height=320)
