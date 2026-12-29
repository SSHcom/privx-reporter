from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as logins_data


def render(window: str) -> None:
    st.subheader("Logins")
    st.caption("Source: Synced DB (requires Sync Server)")

    data = logins_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    rows = data["rows"]
    if not rows:
        st.info("No logins found in the selected window.")
        return

    frame = pd.DataFrame(rows)
    frame["bucket"] = pd.to_datetime(frame["bucket"])
    pivot = frame.pivot_table(index="bucket", columns="kind", values="count", aggfunc="sum", fill_value=0)
    full_index = pd.date_range(
        data["first_bucket"], data["last_bucket"], freq=pd.Timedelta(seconds=data["bucket_seconds"])
    )
    # Both lines are always shown, also when one kind has no logins.
    pivot = pivot.reindex(index=full_index, columns=[logins_data.PEOPLE, logins_data.API_CLIENTS], fill_value=0)

    st.line_chart(pivot, width="stretch", height=320)
