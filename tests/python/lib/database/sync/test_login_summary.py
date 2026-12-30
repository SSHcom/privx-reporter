"""Tests for the logins sync."""

from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from lib.database.sync import login_summary
from lib.database.sync.login_summary import Login

MODULE = "lib.database.sync.login_summary"
BUCKET = datetime(2026, 12, 17, 14, tzinfo=UTC)


def _event(created: str, user_id: str | None = "u1", event_id: str = "100", **message: str) -> dict[str, Any]:
    return {"event_id": event_id, "created": created, "message": {"userID": user_id, **message}}


def _person(created: str, user_id: str = "u1") -> dict[str, Any]:
    return _event(created, user_id, **{"authentication-method": "PASSWORD", "backend-name": "Local"})


@pytest.fixture
def connection() -> Iterator[MagicMock]:
    mock_connection = MagicMock()
    mock_connection.begin.side_effect = lambda: nullcontext()
    with patch(f"{MODULE}.use_database", return_value=SimpleNamespace(connection=mock_connection)):
        yield mock_connection


def _written_values(connection: MagicMock) -> dict[str, Any]:
    return dict(connection.execute.call_args.args[0].compile().params)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("hour", "minute", "bucket_hour", "quarter"),
    [(14, 0, 14, "1"), (14, 14, 14, "1"), (14, 15, 14, "2"), (15, 0, 14, "5"), (15, 59, 14, "8"), (0, 1, 0, "1")],
)
def test_bucket_and_quarter(hour: int, minute: int, bucket_hour: int, quarter: str) -> None:
    timestamp = datetime(2026, 12, 17, hour, minute, 59, 999999, tzinfo=UTC)

    assert login_summary._bucket_start(timestamp) == datetime(2026, 12, 17, bucket_hour, tzinfo=UTC)
    assert login_summary._quarter(timestamp) == quarter


@pytest.mark.unit
@pytest.mark.parametrize(
    ("message", "is_api_client"),
    [
        ({"authentication-method": "OpenId Connect", "backend-name": "Entra"}, False),
        ({"authentication-method": "PASSWORD", "backend-name": "API clients"}, True),
        ({"backend-name": "Local"}, True),
    ],
)
def test_parse_login_kind(message: dict[str, str], is_api_client: bool) -> None:
    login = login_summary._parse_login(_event("2026-12-17T14:01:02.12345Z", **message))

    assert login == Login(datetime(2026, 12, 17, 14, 1, 2, 123450, tzinfo=UTC), "u1", is_api_client)


@pytest.mark.unit
def test_parse_login_skips_other_events_and_missing_user() -> None:
    assert login_summary._parse_login(_event("2026-12-17T14:00:00Z", event_id="106")) is None
    assert login_summary._parse_login(_event("2026-12-17T14:00:00Z", user_id=None)) is None


@pytest.mark.unit
def test_fetch_logins_paginates_and_leaves_bucket_end_to_next_bucket() -> None:
    pages = [
        {"items": [_person("2026-12-17T14:00:00Z"), _person("2026-12-17T15:59:59Z")]},
        {"items": [_person("2026-12-17T16:00:00Z")]},
    ]
    end = datetime(2026, 12, 17, 16, tzinfo=UTC)

    with patch(f"{MODULE}.report_api.get_audit_events", side_effect=pages) as mock_get:
        logins = login_summary._fetch_logins(MagicMock(), BUCKET, BUCKET, end, batch_size=2)

    assert [login.timestamp.hour for login in logins] == [14, 15]
    assert [call.kwargs["offset"] for call in mock_get.call_args_list] == [0, 2]
    assert mock_get.call_args.kwargs["keywords"] == "User-logged-in"


@pytest.mark.unit
def test_merge_bucket_inserts_new_row(connection: MagicMock) -> None:
    connection.execute.return_value.one_or_none.return_value = None
    logins = [
        Login(BUCKET.replace(minute=1), "u1", False),
        Login(BUCKET.replace(minute=2), "u1", False),
        Login(BUCKET.replace(minute=20), "c1", True),
    ]

    assert login_summary._merge_bucket(BUCKET, logins) == 3

    assert _written_values(connection) == {
        "timestamp": datetime(2026, 12, 17, 14),
        "last_synced": datetime(2026, 12, 17, 14, 20),
        "people": {"u1": {"1": 2}},
        "api_clients": {"c1": {"2": 1}},
    }


@pytest.mark.unit
def test_merge_bucket_adds_only_logins_newer_than_last_synced(connection: MagicMock) -> None:
    connection.execute.return_value.one_or_none.return_value = SimpleNamespace(
        last_synced=datetime(2026, 12, 17, 14, 5), people={"u1": {"1": 2}}, api_clients={}
    )
    logins = [Login(BUCKET.replace(minute=minute), "u1", False) for minute in (4, 5, 6, 16)]

    assert login_summary._merge_bucket(BUCKET, logins) == 2

    values = _written_values(connection)
    assert values["people"] == {"u1": {"1": 3, "2": 1}}
    assert values["last_synced"] == datetime(2026, 12, 17, 14, 16)


@pytest.mark.unit
def test_merge_bucket_writes_nothing_without_new_logins(connection: MagicMock) -> None:
    assert login_summary._merge_bucket(BUCKET, []) == 0
    connection.execute.assert_not_called()

    connection.execute.return_value.one_or_none.return_value = SimpleNamespace(
        last_synced=datetime(2026, 12, 17, 14, 5), people={"u1": {"1": 1}}, api_clients={}
    )
    assert login_summary._merge_bucket(BUCKET, [Login(BUCKET.replace(minute=5), "u1", False)]) == 0
    connection.execute.assert_called_once()


@pytest.mark.unit
@pytest.mark.parametrize(
    ("last_synced", "max_range_hours", "expected"),
    [
        (None, 2191, datetime(2026, 12, 17, 12, tzinfo=UTC)),
        (datetime(2026, 12, 17, 9, 30), 2191, datetime(2026, 12, 17, 9, 30, tzinfo=UTC)),
        (datetime(2026, 12, 17, 9, 30), 1, datetime(2026, 12, 17, 13, 5, tzinfo=UTC)),
        (datetime(2026, 1, 1), 2191, datetime(2026, 11, 16, 14, 5, tzinfo=UTC)),
    ],
)
def test_get_start_time(
    connection: MagicMock, last_synced: datetime | None, max_range_hours: int, expected: datetime
) -> None:
    connection.execute.return_value.scalar.return_value = last_synced

    start = login_summary._get_start_time(datetime(2026, 12, 17, 14, 5, tzinfo=UTC), 10, max_range_hours)

    assert start == expected


@pytest.mark.unit
def test_sync_stops_at_failed_bucket() -> None:
    """A later bucket must not be stored after a failure, or the failed one would never be retried."""
    now = datetime(2026, 12, 17, 17, tzinfo=UTC)
    with (
        patch(f"{MODULE}.datetime", MagicMock(now=MagicMock(return_value=now))),
        patch(f"{MODULE}._get_start_time", return_value=datetime(2026, 12, 17, 11, tzinfo=UTC)),
        patch(f"{MODULE}._fetch_logins", side_effect=[[], RuntimeError("boom"), []]) as mock_fetch,
        patch(f"{MODULE}._merge_bucket", return_value=3) as mock_merge,
    ):
        assert login_summary.sync_login_summary(MagicMock(), 10, 100, 2191) == 3

    assert mock_fetch.call_count == 2
    mock_merge.assert_called_once()


@pytest.mark.unit
@pytest.mark.parametrize(
    ("start", "expected_start"),
    [
        (datetime(2026, 12, 17, 13, 30, tzinfo=UTC), datetime(2026, 12, 17, 12, tzinfo=UTC)),
        (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 11, 16, 16, tzinfo=UTC)),
    ],
)
def test_backfill_starts_on_bucket_boundary_within_retention(start: datetime, expected_start: datetime) -> None:
    end = datetime(2026, 12, 17, 17, tzinfo=UTC)
    with (
        patch(f"{MODULE}._fetch_logins", return_value=[]) as mock_fetch,
        patch(f"{MODULE}._merge_bucket", return_value=1) as mock_merge,
    ):
        total = login_summary.backfill_login_summary(MagicMock(), start, end, 100)

    ranges = [call.args[2:4] for call in mock_fetch.call_args_list]
    assert ranges[0][0] == expected_start
    assert ranges[-1] == (datetime(2026, 12, 17, 16, tzinfo=UTC), end)
    assert total == mock_merge.call_count == len(ranges)


@pytest.mark.unit
def test_backfill_reports_failure() -> None:
    with patch(f"{MODULE}._fetch_logins", side_effect=RuntimeError("boom")), pytest.raises(RuntimeError, match="boom"):
        login_summary.backfill_login_summary(MagicMock(), BUCKET, BUCKET.replace(hour=15), 100)
