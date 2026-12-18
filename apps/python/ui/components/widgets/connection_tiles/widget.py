from __future__ import annotations

import streamlit as st

from ui.components.widgets.connections_by_type import data as connections_data

TILE_TYPES = ("SSH", "RDP", "WEB")


def render(window: str) -> None:
    """Show total synced connections per type for the window (same data as Connections by type)."""
    data = connections_data.fetch_data(window)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    totals = dict.fromkeys(TILE_TYPES, 0)
    for row in data["rows"]:
        if row["type"] in totals:
            totals[row["type"]] += row["count"]

    for column, conn_type in zip(st.columns(len(TILE_TYPES)), TILE_TYPES, strict=True):
        column.metric(conn_type, totals[conn_type])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
