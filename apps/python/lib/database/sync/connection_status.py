"""Update synced connections that were still open when they were stored."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

import lib.report_api as report_api
from lib.clients.postgresql import use_database
from lib.clients.privx.retry import is_retryable
from lib.database.models.sync.connection import ConnectionTable
from lib.utils.date import format_iso_timestamp

if TYPE_CHECKING:
    import privx_api

logger = logging.getLogger(__name__)

OPEN_STATUS = "CONNECTED"
# Limits the run time of one sync cycle. The rest is handled by the following runs.
MAX_UPDATES_PER_RUN = 200

# Connections that PrivX no longer has. Remembered so that they do not use up the limit on every run.
_missing_ids: set[str] = set()


def _fetch_open_ids(api: privx_api.PrivXAPI, since: datetime, batch_size: int) -> set[str]:
    """Ids of the connections that are open in PrivX and started at or after `since`."""
    search_payload = {
        "status": [OPEN_STATUS],
        "connected": {"start": format_iso_timestamp(since), "end": format_iso_timestamp(datetime.now(UTC))},
    }
    open_ids: set[str] = set()
    offset = 0
    while True:
        items = report_api.search_connections(
            api,
            offset=offset,
            limit=batch_size,
            search_payload=search_payload,
            propagate_errors=True,
        )["items"]
        open_ids.update(item["id"] for item in items)
        if len(items) < batch_size:
            return open_ids
        offset += batch_size


def update_connection_status(api: privx_api.PrivXAPI, batch_size: int) -> int:
    """Refresh stored open connections that have ended in PrivX. Returns the number of updates."""
    table = ConnectionTable
    db = use_database("data")
    with db.connection.begin():
        stored = db.connection.execute(
            select(table.c.timestamp, table.c.record_id, table.c.data["id"].astext.label("connection_id"))
            .where(table.c.data.contains({"status": OPEN_STATUS}))
            .order_by(table.c.timestamp)
        ).fetchall()

    candidates = [row for row in stored if row.connection_id not in _missing_ids]
    if not candidates:
        return 0

    try:
        # The margin keeps the oldest connection inside the range despite rounding of the timestamp.
        since = candidates[0].timestamp.replace(tzinfo=UTC) - timedelta(minutes=1)
        open_ids = _fetch_open_ids(api, since, batch_size)
    except Exception as error:
        logger.error("Connection status update skipped, could not list open connections: %s", error)
        return 0

    ended = [row for row in candidates if row.connection_id not in open_ids]
    updated = 0
    for row in ended[:MAX_UPDATES_PER_RUN]:
        try:
            connection = report_api.get_connection(api, row.connection_id)
        except Exception as error:
            logger.error("Could not fetch connection %s: %s", row.connection_id, error)
            if is_retryable(error):
                break
            continue

        if connection is None:
            _missing_ids.add(row.connection_id)
            continue

        with db.connection.begin():
            db.connection.execute(
                table.update()
                .where(table.c.timestamp == row.timestamp, table.c.record_id == row.record_id)
                # Merged, because a single connection lacks some fields of a search result, such as `tags`.
                .values(data=table.c.data.concat(connection))
            )
        updated += 1

    if ended:
        logger.info("Updated %s of %s ended connections", updated, len(ended))
    return updated
