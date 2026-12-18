from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data as health_data


def render() -> None:
    """Show the current health of each PrivX server, Carrier, Extender and web proxy."""
    st.subheader("Instance health")
    st.caption(
        "Source: live PrivX API. Shows the current state, independent of Window. "
        "PrivX servers do not report disk usage here, see Disk used on PrivX servers."
    )

    data = health_data.fetch_data()

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if not data["rows"]:
        st.warning("PrivX returned no components.")
        return

    st.dataframe(pd.DataFrame(data["rows"]), hide_index=True, width="stretch")
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
