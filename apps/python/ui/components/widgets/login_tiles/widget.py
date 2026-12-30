from __future__ import annotations

import streamlit as st

from ui.components.widgets.logins import data as logins_data


def render(window: str) -> None:
    """Show unique people and API clients logged in during the window (same data as Logins)."""
    data = logins_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    people_column, api_clients_column = st.columns(2)
    people_column.metric("Unique people logged in", data["unique"][logins_data.PEOPLE])
    api_clients_column.metric("Unique API clients", data["unique"][logins_data.API_CLIENTS])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
