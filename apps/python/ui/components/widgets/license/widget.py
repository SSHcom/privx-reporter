from __future__ import annotations

import streamlit as st

from . import data as license_data

# Dates and "used / limit" values are wider than plain counts, so they get a smaller font than other tiles.
_TILES_KEY = "license_tiles"
_TILES_STYLE = f'<style>.st-key-{_TILES_KEY} [data-testid="stMetricValue"] {{ font-size: 1.25rem; }}</style>'


def render() -> None:
    """Show the license status, expiry, usage against the limits and last refresh."""
    st.subheader("License")
    st.caption("Source: live PrivX API. Shows the current state, independent of Window.")

    data = license_data.fetch_data()

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    if data["status"] != license_data.STATUS_VALID or data["message"]:
        st.warning(f"License status {data['status']}. {data['message']}".strip())
    if data["stale"]:
        st.warning(f"PrivX has not refreshed the license in the last {license_data.STALE_HOURS} hours.")

    st.html(_TILES_STYLE)
    with st.container(key=_TILES_KEY):
        status_column, expiry_column, users_column, hosts_column, refresh_column = st.columns(5)
    status_column.metric("Status", data["status"])
    expiry_column.metric("Expires", data["expires"])
    if data["days_left"] is not None:
        expiry_column.caption(f"{data['days_left']} days left" if data["days_left"] >= 0 else "Expired")
    users_column.metric("Users in use", data["users"])
    hosts_column.metric("Hosts in use", data["hosts"])
    refresh_column.metric("Last refresh (UTC)", "Offline license" if data["offline"] else data["last_refresh"])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
