# Not shown in any dashboard view at the moment. Kept for possible later use.
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as rotation_data

# Same colors as the Splunk panel.
_COLORS = {rotation_data.FAILED: "#DC4E41", rotation_data.SUCCEEDED: "#53A051"}


def render(window: str) -> None:
    st.subheader("Password rotation")
    st.caption("Source: Synced DB (requires Sync Server). Counts audit events, which may include retries.")

    data = rotation_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    rows = data["rows"]
    if not rows:
        st.info("No password rotation events found in the selected window.")
        return

    frame = pd.DataFrame(rows)
    frame["bucket"] = pd.to_datetime(frame["bucket"])
    pivot = frame.pivot_table(index="bucket", columns="result", values="count", aggfunc="sum", fill_value=0)
    full_index = pd.date_range(
        data["first_bucket"], data["last_bucket"], freq=pd.Timedelta(seconds=data["bucket_seconds"])
    )
    # Both results are always shown, also when one has no events.
    pivot = pivot.reindex(index=full_index, columns=list(_COLORS), fill_value=0)

    st.bar_chart(pivot, color=list(_COLORS.values()), stack=True, width="stretch", height=320)
