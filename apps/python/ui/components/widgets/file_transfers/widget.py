# Not shown in any dashboard view at the moment. Kept for possible later use.
from __future__ import annotations

import streamlit as st

from ui.components.widgets.event_counts import data as event_counts_data

# One row of tiles per direction.
_TILE_ROWS: tuple[dict[int, str], ...] = (
    {320: "Uploads", 322: "Uploads rejected", 342: "Uploads blocked (ICAP)"},
    {321: "Downloads", 323: "Downloads rejected", 343: "Downloads blocked (ICAP)"},
)
EVENT_CODES = tuple(code for tiles in _TILE_ROWS for code in tiles)


def render(window: str) -> None:
    """Show the number of file transfer events per direction and result for the window."""
    st.subheader("File transfers")
    st.caption("Source: Synced DB (requires Sync Server). Counts audit events.")

    data = event_counts_data.fetch_data(window, EVENT_CODES)

    error_message = str(data.get("error", "")).strip()
    if error_message:
        st.error(error_message)
        return

    for tiles in _TILE_ROWS:
        for column, (code, label) in zip(st.columns(len(tiles)), tiles.items(), strict=True):
            column.metric(label, data["totals"][code])
    st.caption(f"Last Updated: {data.get('updated_at', '-')}")
