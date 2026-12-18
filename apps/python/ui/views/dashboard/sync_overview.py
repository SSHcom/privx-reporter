"""Sync Overview dashboard view — overview based on synced events and connections."""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from ui.components.widgets.connection_mode import widget as connection_mode_widget
from ui.components.widgets.connection_tiles import widget as connection_tiles_widget
from ui.components.widgets.connections_by_type import data as connections_data
from ui.components.widgets.connections_by_type import widget as connections_by_type_widget
from ui.components.widgets.top_target_hosts import widget as top_target_hosts_widget
from ui.components.widgets.top_users import widget as top_users_widget
from ui.services import sync_availability

if TYPE_CHECKING:
    from collections.abc import Callable


def render() -> None:
    """Render the Sync Overview dashboard view."""
    st.subheader("Overview based on synced events and connections")

    window = st.selectbox(
        "Window",
        options=list(connections_data.WINDOWS),
        index=list(connections_data.WINDOWS).index(connections_data.DEFAULT_WINDOW),
        key="sync_overview_window",
    )

    connections_synced = sync_availability.connections_synced()

    def connection_widget(title: str | None, widget_render: Callable[[str], None]) -> None:
        if connections_synced:
            widget_render(window)
        else:
            sync_availability.connections_placeholder(title)

    connection_widget("Connections by type", connections_by_type_widget.render)
    connection_widget(None, connection_tiles_widget.render)
    connection_widget("Connection mode", connection_mode_widget.render)
    hosts_column, users_column = st.columns(2)
    with hosts_column:
        connection_widget("Top target hosts", top_target_hosts_widget.render)
    with users_column:
        connection_widget("Top users", top_users_widget.render)
