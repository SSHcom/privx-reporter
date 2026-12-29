"""Database queries for selecting which audit events are synced."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select, update

from administration.event._shared import read_fixed_event_codes
from lib.clients.postgresql import use_database
from lib.database.models.admin.audit_event_sync_table import AuditEventSyncTable

if TYPE_CHECKING:
    from collections.abc import Iterable

# Audit event codes used by the "Sync Overview" dashboard (see SYNC_OVERVIEW.md).
SYNC_OVERVIEW_EVENT_CODES: frozenset[int] = frozenset(
    {301, 303, 304, 900, 320, 321, 322, 323, 342, 343, 1301, 1706, 1707, 2000, 2306}
)

# Audit event codes with severity Alert or Critical, for the "Critical alerts" widget on the same dashboard.
# 1301 and 1706 are also in the list above, because other widgets use them too.
SYNC_OVERVIEW_ALERT_EVENT_CODES: frozenset[int] = frozenset(
    {0, 1, 99, 325, 335, 338, 405, 930, 932, 1001, 1002, 1003, 1006, 1301, 1608, 1706, 2003, 2308, 2311}
)


def list_event_sync_rows() -> list[dict[str, object]]:
    """Return all events with their sync state and whether they are fixed (not editable)."""
    fixed_codes = read_fixed_event_codes()
    db = use_database("admin")
    result = db.connection.execute(
        select(
            AuditEventSyncTable.c.code,
            AuditEventSyncTable.c.name,
            AuditEventSyncTable.c.severity,
            AuditEventSyncTable.c.description,
            AuditEventSyncTable.c.enabled,
        ).order_by(AuditEventSyncTable.c.code)
    )
    return [
        {
            "code": int(row.code),
            "name": str(row.name),
            "severity": str(row.severity),
            "description": str(row.description),
            "enabled": bool(row.enabled),
            "fixed": int(row.code) in fixed_codes,
        }
        for row in result
    ]


def set_events_enabled(codes: Iterable[int], enabled: bool) -> int:
    """Enable or disable syncing for the given event codes, skipping fixed ones.

    Returns the number of rows updated.
    """
    editable_codes = set(codes) - read_fixed_event_codes()
    if not editable_codes:
        return 0

    stmt = update(AuditEventSyncTable).where(AuditEventSyncTable.c.code.in_(editable_codes)).values(enabled=enabled)
    db = use_database("admin")
    with db.connection.begin():
        result = db.connection.execute(stmt)
    return int(result.rowcount)
