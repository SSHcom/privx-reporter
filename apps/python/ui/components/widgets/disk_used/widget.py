from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as disk_data


def render() -> None:
    """Show the latest disk usage PrivX has reported per server and path."""
    st.subheader("Disk used on PrivX servers")
    st.caption(
        "Source: Synced DB (requires Sync Server). Latest reading from the last 3 hours, independent of Window. "
        "PrivX only reports paths above its own alert level."
    )

    data = disk_data.fetch_data()

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if not data["rows"]:
        st.info(
            "No disk alerts synced in the last 3 hours. Either usage is below PrivX's alert level, "
            "or events are not being synced."
        )
        return

    st.dataframe(pd.DataFrame(data["rows"]), hide_index=True, width="stretch")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
