"""Overview dashboard view — based on synced data and live PrivX status."""

from __future__ import annotations

import streamlit as st

from ui.components.widgets.connection_tiles import widget as connection_tiles_widget
from ui.components.widgets.connections_by_type import data as connections_data
from ui.components.widgets.connections_by_type import widget as connections_by_type_widget
from ui.components.widgets.critical_alerts import widget as critical_alerts_widget
from ui.components.widgets.disk_used import data as disk_used_data
from ui.components.widgets.disk_used import widget as disk_used_widget
from ui.components.widgets.file_transfer_trail import data as file_transfer_trail_data
from ui.components.widgets.file_transfer_trail import widget as file_transfer_trail_widget
from ui.components.widgets.instance_health import widget as instance_health_widget
from ui.components.widgets.license import widget as license_widget
from ui.components.widgets.login_tiles import widget as login_tiles_widget
from ui.components.widgets.logins import widget as logins_widget
from ui.components.widgets.password_rotation_failed_trail import data as rotation_failed_trail_data
from ui.components.widgets.password_rotation_failed_trail import widget as rotation_failed_trail_widget
from ui.db.event_sync_queries import DASHBOARD_ALERT_EVENT_CODES
from ui.services import sync_availability
from ui.views.dashboard import render_connection_widget, render_event_widget


def render() -> None:
    """Render the Overview dashboard view."""
    st.subheader("Overview based on synced events and connections, and live PrivX status")

    window = st.selectbox(
        "Window",
        options=list(connections_data.WINDOWS),
        index=list(connections_data.WINDOWS).index(connections_data.DEFAULT_WINDOW),
        key="dashboard_overview_window",
    )

    instance_health_widget.render()

    if sync_availability.logins_synced():
        logins_widget.render(window)
        login_tiles_widget.render(window)
    else:
        sync_availability.logins_placeholder("Logins")

    render_connection_widget("Connections by type", window, connections_by_type_widget.render)
    render_connection_widget(None, window, connection_tiles_widget.render)
    render_event_widget(
        "File transfer trail", file_transfer_trail_data.EVENT_STATUSES, window, file_transfer_trail_widget.render
    )
    render_event_widget(
        "Password rotation failed trail",
        rotation_failed_trail_data.EVENT_CODES,
        window,
        rotation_failed_trail_widget.render,
    )

    # Shown even when only some codes are synced. The widget lists the missing ones.
    missing_alert_codes = sync_availability.missing_event_codes(DASHBOARD_ALERT_EVENT_CODES)
    if len(missing_alert_codes) == len(DASHBOARD_ALERT_EVENT_CODES):
        sync_availability.events_placeholder("Critical alerts", missing_alert_codes)
    else:
        critical_alerts_widget.render(window, missing_alert_codes)

    missing_disk_codes = sync_availability.missing_event_codes(disk_used_data.EVENT_CODES)
    if missing_disk_codes:
        sync_availability.events_placeholder("Disk used on PrivX servers", missing_disk_codes)
    else:
        disk_used_widget.render()

    license_widget.render()
