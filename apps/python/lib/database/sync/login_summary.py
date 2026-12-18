"""Sync PrivX logins (audit event 100) as per-user counts instead of raw events."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, NamedTuple

from sqlalchemy import func, select

import lib.report_api as report_api
from lib.clients.postgresql import use_database
from lib.clients.privx.retry import with_retry
from lib.database.models.sync.login_summary import LoginSummaryTable
from lib.utils.date import format_iso_timestamp, parse_iso_timestamp

if TYPE_CHECKING:
    from collections.abc import Iterator

logger = logging.getLogger(__name__)

LOGIN_EVENT_ID = "100"
# The API has no event code filter, but a keyword search on the event name matches these events.
LOGIN_EVENT_NAME = "User-logged-in"
API_CLIENTS_BACKEND = "API clients"

BUCKET_HOURS = 2
QUARTER_MINUTES = 15
# Matches the retention policy of login_summary: older buckets would be dropped again.
RETENTION_HOURS = 31 * 24

# {user_id: {quarter: login_count}}
LoginCounts = dict[str, dict[str, int]]


class Login(NamedTuple):
    timestamp: datetime
    user_id: str
    is_api_client: bool


def sync_login_summary(api: object, range_minutes: int, batch_size: int, max_range_hours: int) -> int:
    """Count logins newer than the last synced one into login_summary. Returns the number of logins added."""
    logger.info("---- Syncing logins... ----")
    end = datetime.now(UTC)
    start = _get_start_time(end, range_minutes, max_range_hours)
    total = 0

    for bucket, bucket_start, bucket_end in _split_into_buckets(start, end):
        try:
            total += _merge_bucket(bucket, _fetch_logins(api, bucket, bucket_start, bucket_end, batch_size))
        except Exception as error:
            # Later buckets must wait: the next run continues from the newest login stored so far.
            logger.error("Logins sync aborted at bucket %s: %s", bucket, error)
            break

    logger.info("Total logins added: %s", total)
    return total


def backfill_login_summary(api: object, start: datetime, end: datetime, batch_size: int) -> int:
    """Fill buckets without a row. Existing rows only get logins newer than their last_synced."""
    logger.info("---- Backfilling logins... ----")
    # Start on a bucket boundary: the part of a bucket before its first synced login cannot be added later.
    start = _bucket_start(max(start, end - timedelta(hours=RETENTION_HOURS)))
    logger.info("Range: %s to %s", start, end)
    total = 0

    for bucket, bucket_start, bucket_end in _split_into_buckets(start, end):
        added = _merge_bucket(bucket, _fetch_logins(api, bucket, bucket_start, bucket_end, batch_size))
        logger.info("Added %s logins to bucket %s", added, bucket)
        total += added

    return total


def _split_into_buckets(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime, datetime]]:
    """Yield (bucket, start, end) for the part of each bucket that is within the range."""
    while start < end:
        bucket = _bucket_start(start)
        bucket_end = min(bucket + timedelta(hours=BUCKET_HOURS), end)
        yield bucket, start, bucket_end
        start = bucket_end


def _get_start_time(now: datetime, range_minutes: int, max_range_hours: int) -> datetime:
    db = use_database("data")
    with db.connection.begin():
        last_synced = db.connection.execute(select(func.max(LoginSummaryTable.c.last_synced))).scalar()

    if last_synced is None:
        start = _bucket_start(now - timedelta(minutes=range_minutes))
    else:
        start = last_synced.replace(tzinfo=UTC)

    return max(start, now - timedelta(hours=min(max_range_hours, RETENTION_HOURS)))


def _bucket_start(timestamp: datetime) -> datetime:
    return timestamp.replace(hour=timestamp.hour - timestamp.hour % BUCKET_HOURS, minute=0, second=0, microsecond=0)


def _quarter(timestamp: datetime) -> str:
    """Number ("1"-"8") of the 15-minute slot within the bucket."""
    return str((timestamp - _bucket_start(timestamp)) // timedelta(minutes=QUARTER_MINUTES) + 1)


def _fetch_logins(api: object, bucket: datetime, start: datetime, end: datetime, batch_size: int) -> list[Login]:
    logins: list[Login] = []
    offset = 0

    while True:
        page_offset = offset
        items = with_retry(
            lambda: report_api.get_audit_events(
                api,
                format_iso_timestamp(start),
                format_iso_timestamp(end),
                offset=page_offset,
                limit=batch_size,
                keywords=LOGIN_EVENT_NAME,
                propagate_errors=True,
            ),
            operation="fetch logins",
        )["items"]

        for item in items:
            login = _parse_login(item)
            # A login exactly on the bucket end belongs to the next bucket.
            if login is not None and _bucket_start(login.timestamp) == bucket:
                logins.append(login)

        if len(items) < batch_size:
            return logins
        offset += batch_size


def _parse_login(event: dict[str, Any]) -> Login | None:
    # The keyword search is a text search, so other events may mention the event name.
    if str(event.get("event_id")) != LOGIN_EVENT_ID:
        return None

    message = event.get("message") or {}
    user_id = message.get("userID")
    if not user_id:
        logger.warning("Skipping login event without userID (created %s)", event.get("created"))
        return None

    return Login(
        timestamp=parse_iso_timestamp(event["created"]).astimezone(UTC),
        user_id=user_id,
        is_api_client=message.get("backend-name") == API_CLIENTS_BACKEND or not message.get("authentication-method"),
    )


def _merge_bucket(bucket: datetime, logins: list[Login]) -> int:
    """Add logins to the bucket row and advance its last_synced in one transaction."""
    if not logins:
        return 0

    table = LoginSummaryTable
    # Columns are naive UTC.
    bucket_key = bucket.replace(tzinfo=None)

    db = use_database("data")
    with db.connection.begin():
        row = db.connection.execute(
            select(table).where(table.c.timestamp == bucket_key).with_for_update()
        ).one_or_none()
        if row is not None:
            last_synced = row.last_synced.replace(tzinfo=UTC)
            logins = [login for login in logins if login.timestamp > last_synced]
            if not logins:
                return 0

        people: LoginCounts = row.people if row is not None else {}
        api_clients: LoginCounts = row.api_clients if row is not None else {}
        _add_logins(people, api_clients, logins)

        values = {
            "last_synced": max(login.timestamp for login in logins).replace(tzinfo=None),
            "people": people,
            "api_clients": api_clients,
        }
        if row is None:
            # No conflict handling: if another process created the row meanwhile, fail and let the next run merge.
            db.connection.execute(table.insert().values(timestamp=bucket_key, **values))
        else:
            db.connection.execute(table.update().where(table.c.timestamp == bucket_key).values(**values))

    return len(logins)


def _add_logins(people: LoginCounts, api_clients: LoginCounts, logins: list[Login]) -> None:
    for login in logins:
        quarters = (api_clients if login.is_api_client else people).setdefault(login.user_id, {})
        quarter = _quarter(login.timestamp)
        quarters[quarter] = quarters.get(quarter, 0) + 1
