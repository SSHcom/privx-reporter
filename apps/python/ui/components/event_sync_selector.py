"""Collapsible selector for choosing which audit events are synced."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.db.event_sync_queries import (
    SYNC_OVERVIEW_ALERT_EVENT_CODES,
    SYNC_OVERVIEW_EVENT_CODES,
    list_event_sync_rows,
    set_events_enabled,
)

EVENT_SYNC_ANCHOR = "event-sync"
_FEEDBACK_KEY = "event_sync_selector_feedback"


def _apply(codes: list[int], enabled: bool) -> None:
    try:
        updated = set_events_enabled(codes, enabled)
    except Exception as exc:
        st.session_state[_FEEDBACK_KEY] = ("error", f"Failed to update events: {exc}")
    else:
        st.session_state[_FEEDBACK_KEY] = (
            "success",
            f"{'Enabled' if enabled else 'Disabled'} syncing for {updated} event(s).",
        )
    st.rerun()


_WARNING_TEXT = """\
#### ⚠️ IMPORTANT – Read before enabling more events

**Fixed events** are always synced when audit event sync is enabled. Some reports depend on them, so they \
cannot be disabled.

**All other events are optional.** Enable them only if you need them for:

- the **Sync Overview** dashboard widgets (use *Show: Sync Overview* and *Show: Sync Overview – Alerts* \
to list these events), or
- your own use: custom reports, or external tools that read the events from the sync database table.

**Disable events that are not used for anything.** Every occurrence of an enabled event is stored as a database \
record. For example, user login (event 100) could occur hundreds of times per hour. On a busy system, syncing \
everything can add **more than 10,000 records per day**, which grows the database and slows down queries and sync \
runs.
"""


def render_event_sync_selector() -> None:
    """Render the event sync selection block (filters, editable table, save)."""
    try:
        rows = list_event_sync_rows()
    except Exception as exc:
        st.error(f"Failed to read events: {exc}")
        return

    enabled_count = sum(1 for row in rows if row["enabled"])
    with st.expander(f"Event sync selection ({enabled_count} of {len(rows)} enabled)", expanded=False):
        feedback = st.session_state.pop(_FEEDBACK_KEY, None)
        if feedback:
            getattr(st, feedback[0])(feedback[1])

        st.warning(_WARNING_TEXT)

        df = pd.DataFrame(rows)
        search_col, severity_col, state_col = st.columns([2, 2, 2])
        search = search_col.text_input("Search", key="event_sync_search", placeholder="Name or description")
        severities = severity_col.multiselect("Severity", sorted(df["severity"].unique()), key="event_sync_severity")
        state = state_col.radio(
            "Show",
            ["All", "Enabled", "Disabled", "Fixed", "Sync Overview", "Sync Overview – Alerts"],
            horizontal=True,
            key="event_sync_state",
        )

        mask = pd.Series(True, index=df.index)
        if search.strip():
            needle = search.strip()
            mask &= df["name"].str.contains(needle, case=False, regex=False) | df["description"].str.contains(
                needle, case=False, regex=False
            )
        if severities:
            mask &= df["severity"].isin(severities)
        if state == "Enabled":
            mask &= df["enabled"]
        elif state == "Disabled":
            mask &= ~df["enabled"]
        elif state == "Fixed":
            mask &= df["fixed"]
        elif state == "Sync Overview":
            mask &= df["code"].isin(SYNC_OVERVIEW_EVENT_CODES)
        elif state == "Sync Overview – Alerts":
            mask &= df["code"].isin(SYNC_OVERVIEW_ALERT_EVENT_CODES)
        shown = df[mask]
        editable_codes = [int(c) for c in shown.loc[~shown["fixed"], "code"]]

        enable_col, disable_col = st.columns(2)
        if enable_col.button(f"Enable all shown ({len(editable_codes)})", disabled=not editable_codes):
            _apply(editable_codes, True)
        if disable_col.button(f"Disable all shown ({len(editable_codes)})", disabled=not editable_codes):
            _apply(editable_codes, False)

        st.caption("Fixed events are always synced and cannot be changed. Save before changing filters.")

        view = shown.assign(sync=shown["enabled"]).rename(
            columns={"code": "Code", "name": "Name", "severity": "Severity", "description": "Description"}
        )
        view["Fixed"] = view["fixed"]
        view = view[["sync", "Name", "Code", "Severity", "Fixed", "Description"]].rename(columns={"sync": "Sync"})
        edited = st.data_editor(
            view,
            hide_index=True,
            width="stretch",
            height=400,
            disabled=["Name", "Code", "Severity", "Fixed", "Description"],
            key="event_sync_editor",
        )

        changed = edited[(edited["Sync"] != view["Sync"]) & ~edited["Fixed"]]
        if st.button("Save event selection", disabled=changed.empty):
            to_enable = [int(c) for c in changed.loc[changed["Sync"], "Code"]]
            to_disable = [int(c) for c in changed.loc[~changed["Sync"], "Code"]]
            try:
                set_events_enabled(to_enable, True)
                set_events_enabled(to_disable, False)
            except Exception as exc:
                st.session_state[_FEEDBACK_KEY] = ("error", f"Failed to save events: {exc}")
            else:
                st.session_state[_FEEDBACK_KEY] = ("success", f"Saved {len(changed)} change(s).")
            st.rerun()
