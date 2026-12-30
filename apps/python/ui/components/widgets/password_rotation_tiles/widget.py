# Not shown in any dashboard view at the moment. Kept for possible later use.
from __future__ import annotations

import streamlit as st

from ui.components.widgets.password_rotation import data as rotation_data


def render(window: str) -> None:
    """Show total failed and succeeded rotation events for the window (same data as Password rotation)."""
    data = rotation_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    totals = dict.fromkeys((rotation_data.FAILED, rotation_data.SUCCEEDED), 0)
    for row in data["rows"]:
        totals[row["result"]] += row["count"]

    failed_column, succeeded_column = st.columns(2)
    failed_column.metric("Failed rotations", totals[rotation_data.FAILED])
    succeeded_column.metric("Succeeded rotations", totals[rotation_data.SUCCEEDED])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
