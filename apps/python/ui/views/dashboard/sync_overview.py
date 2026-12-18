"""Sync Overview dashboard view — overview based on synced data and live PrivX status."""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from ui.components.widgets.api_db_tiles import widget as api_db_tiles_widget
from ui.components.widgets.connection_mode import widget as connection_mode_widget
from ui.components.widgets.connection_outcomes import data as connection_outcomes_data
from ui.components.widgets.connection_outcomes import widget as connection_outcomes_widget
from ui.components.widgets.connection_tiles import widget as connection_tiles_widget
from ui.components.widgets.connections_by_type import data as connections_data
from ui.components.widgets.connections_by_type import widget as connections_by_type_widget
from ui.components.widgets.critical_alerts import widget as critical_alerts_widget
from ui.components.widgets.disk_used import data as disk_used_data
from ui.components.widgets.disk_used import widget as disk_used_widget
from ui.components.widgets.file_transfers import widget as file_transfers_widget
from ui.components.widgets.instance_health import widget as instance_health_widget
from ui.components.widgets.license import widget as license_widget
from ui.components.widgets.login_tiles import widget as login_tiles_widget
from ui.components.widgets.logins import widget as logins_widget
from ui.components.widgets.password_rotation import data as password_rotation_data
from ui.components.widgets.password_rotation import widget as password_rotation_widget
from ui.components.widgets.password_rotation_tiles import widget as password_rotation_tiles_widget
from ui.components.widgets.top_target_hosts import widget as top_target_hosts_widget
from ui.components.widgets.top_users import widget as top_users_widget
from ui.db.event_sync_queries import SYNC_OVERVIEW_ALERT_EVENT_CODES
from ui.services import sync_availability

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


def render() -> None:
    """Render the Sync Overview dashboard view."""
    st.subheader("Overview based on synced events and connections, and live PrivX status")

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

    def event_widget(title: str, codes: Iterable[int], *widget_renders: Callable[[str], None]) -> None:
        missing_codes = sync_availability.missing_event_codes(codes)
        if missing_codes:
            sync_availability.events_placeholder(title, missing_codes)
            return
        for widget_render in widget_renders:
            widget_render(window)

    instance_health_widget.render()

    if sync_availability.logins_synced():
        logins_widget.render(window)
        login_tiles_widget.render(window)
    else:
        sync_availability.logins_placeholder("Logins")

    connection_widget("Connections by type", connections_by_type_widget.render)
    connection_widget(None, connection_tiles_widget.render)
    event_widget("API and database sessions", api_db_tiles_widget.EVENT_CODES, api_db_tiles_widget.render)
    connection_widget("Connection mode", connection_mode_widget.render)
    event_widget(
        "Authenticated, failed and closed", connection_outcomes_data.EVENT_CODES, connection_outcomes_widget.render
    )
    hosts_column, users_column = st.columns(2)
    with hosts_column:
        connection_widget("Top target hosts", top_target_hosts_widget.render)
    with users_column:
        connection_widget("Top users", top_users_widget.render)

    event_widget("File transfers", file_transfers_widget.EVENT_CODES, file_transfers_widget.render)
    event_widget(
        "Password rotation",
        password_rotation_data.EVENT_RESULTS,
        password_rotation_widget.render,
        password_rotation_tiles_widget.render,
    )

    missing_disk_codes = sync_availability.missing_event_codes(disk_used_data.EVENT_CODES)
    if missing_disk_codes:
        sync_availability.events_placeholder("Disk used on PrivX servers", missing_disk_codes)
    else:
        disk_used_widget.render()

    license_widget.render()

    # Shown even when only some codes are synced. The widget lists the missing ones.
    missing_alert_codes = sync_availability.missing_event_codes(SYNC_OVERVIEW_ALERT_EVENT_CODES)
    if len(missing_alert_codes) == len(SYNC_OVERVIEW_ALERT_EVENT_CODES):
        sync_availability.events_placeholder("Critical alerts", missing_alert_codes)
    else:
        critical_alerts_widget.render(window, missing_alert_codes)
