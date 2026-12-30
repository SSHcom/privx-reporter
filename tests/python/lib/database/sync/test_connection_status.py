"""Database tests for the status update of synced connections."""

from collections.abc import Iterator
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.connection import ConnectionTable
from lib.database.sync import connection_status

# Test container from docker-compose-test.yml.
TEST_DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5446/reporter_test"
MODULE = "lib.database.sync.connection_status"


@pytest.fixture
def connection() -> Iterator[Connection]:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as sql_connection:
        # A temporary table hides a migrated connection table and is dropped with the connection.
        sql_connection.execute(text("CREATE TEMP TABLE connection (timestamp timestamp, record_id text, data jsonb)"))
        sql_connection.commit()
        with (
            patch(f"{MODULE}.use_database", return_value=SimpleNamespace(connection=sql_connection)),
            patch(f"{MODULE}._missing_ids", set()),
        ):
            yield sql_connection
    engine.dispose()


def _store(connection: Connection, *ids: str, status: str = "CONNECTED") -> None:
    with connection.begin():
        connection.execute(
            ConnectionTable.insert(),
            [
                {
                    "timestamp": datetime(2026, 12, 17, 8, index),
                    "record_id": connection_id,
                    "data": {"id": connection_id, "status": status, "tags": ["kept"]},
                }
                for index, connection_id in enumerate(ids)
            ],
        )


def _statuses(connection: Connection) -> dict[str, str]:
    with connection.begin():
        rows = connection.execute(select(ConnectionTable.c.record_id, ConnectionTable.c.data)).fetchall()
    return {row.record_id: row.data["status"] for row in rows}


def _ended(api: object, connection_id: str) -> dict:
    return {"id": connection_id, "status": "DISCONNECTED", "duration": 112}


@pytest.mark.database
def test_updates_ended_and_keeps_open_connections(connection: Connection) -> None:
    _store(connection, "ended", "open-1", "open-2")
    pages = [{"items": [{"id": "open-1"}]}, {"items": [{"id": "open-2"}]}, {"items": []}]

    with (
        patch(f"{MODULE}.report_api.search_connections", side_effect=pages) as search,
        patch(f"{MODULE}.report_api.get_connection", side_effect=_ended) as get,
    ):
        assert connection_status.update_connection_status(MagicMock(), batch_size=1) == 1

    assert _statuses(connection) == {"ended": "DISCONNECTED", "open-1": "CONNECTED", "open-2": "CONNECTED"}
    assert get.call_count == 1
    with connection.begin():
        data = connection.execute(
            select(ConnectionTable.c.data).where(ConnectionTable.c.record_id == "ended")
        ).scalar_one()
    assert data == {"id": "ended", "status": "DISCONNECTED", "duration": 112, "tags": ["kept"]}
    payload = search.call_args.kwargs["search_payload"]
    assert payload["status"] == ["CONNECTED"]
    assert payload["connected"]["start"].startswith("2026-12-17T07:59:00")


@pytest.mark.database
def test_no_requests_without_open_connections(connection: Connection) -> None:
    _store(connection, "done", status="DISCONNECTED")

    with patch(f"{MODULE}.report_api.search_connections") as search:
        assert connection_status.update_connection_status(MagicMock(), batch_size=10) == 0

    search.assert_not_called()


@pytest.mark.database
def test_failed_list_request_changes_nothing(connection: Connection) -> None:
    _store(connection, "a")

    with (
        patch(f"{MODULE}.report_api.search_connections", side_effect=RuntimeError("down")),
        patch(f"{MODULE}.report_api.get_connection") as get,
    ):
        assert connection_status.update_connection_status(MagicMock(), batch_size=10) == 0

    get.assert_not_called()
    assert _statuses(connection) == {"a": "CONNECTED"}


@pytest.mark.database
def test_missing_and_failing_connections_do_not_block_others(connection: Connection) -> None:
    _store(connection, "missing", "broken", "ended")

    def get(api: object, connection_id: str) -> dict | None:
        if connection_id == "broken":
            raise RuntimeError("bad response")
        return None if connection_id == "missing" else _ended(api, connection_id)

    with (
        patch(f"{MODULE}.report_api.search_connections", return_value={"items": []}),
        patch(f"{MODULE}.report_api.get_connection", side_effect=get),
    ):
        assert connection_status.update_connection_status(MagicMock(), batch_size=10) == 1

    assert _statuses(connection) == {"missing": "CONNECTED", "broken": "CONNECTED", "ended": "DISCONNECTED"}


@pytest.mark.database
def test_limit_skips_known_missing_connections_on_next_run(connection: Connection) -> None:
    _store(connection, "missing", "first", "second")

    def get(api: object, connection_id: str) -> dict | None:
        return None if connection_id == "missing" else _ended(api, connection_id)

    with (
        patch(f"{MODULE}.MAX_UPDATES_PER_RUN", 1),
        patch(f"{MODULE}.report_api.search_connections", return_value={"items": []}),
        patch(f"{MODULE}.report_api.get_connection", side_effect=get),
    ):
        results = [connection_status.update_connection_status(MagicMock(), batch_size=10) for _ in range(3)]

    assert results == [0, 1, 1]
    assert _statuses(connection) == {"missing": "CONNECTED", "first": "DISCONNECTED", "second": "DISCONNECTED"}
