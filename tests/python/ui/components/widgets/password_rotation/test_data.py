"""Database test for the password rotation widget query."""

from collections.abc import Iterator
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.password_rotation import data as rotation_data

# Test container from docker-compose-test.yml.
TEST_DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5446/reporter_test"


@pytest.fixture
def connection() -> Iterator[Connection]:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as sql_connection:
        # A temporary table hides a migrated audit_event and is dropped with the connection.
        sql_connection.execute(
            text(
                "CREATE TEMP TABLE audit_event "
                "(timestamp timestamp, record_id text, event_id text, event_name text, data jsonb)"
            )
        )
        yield sql_connection
    engine.dispose()


@pytest.mark.database
def test_query_rotations_counts_per_result_and_bucket(connection: Connection) -> None:
    events = [
        (datetime(2026, 12, 17, 11, 59), "1706"),  # before the window
        (datetime(2026, 12, 17, 12, 0), "1706"),
        (datetime(2026, 12, 17, 12, 59), "1706"),
        (datetime(2026, 12, 17, 12, 30), "1707"),
        (datetime(2026, 12, 17, 12, 30), "304"),  # not a rotation event
        (datetime(2026, 12, 17, 13, 0), "1707"),
        (datetime(2026, 12, 17, 13, 31), "1707"),  # after the window
    ]
    connection.execute(
        AuditEventTable.insert(),
        [
            {"timestamp": timestamp, "record_id": str(index), "event_id": event_id, "event_name": "", "data": {}}
            for index, (timestamp, event_id) in enumerate(events)
        ],
    )

    rows = rotation_data._query_rotations(
        connection, datetime(2026, 12, 17, 12), datetime(2026, 12, 17, 13, 30), timedelta(hours=1)
    )

    assert rows == [
        {"bucket": datetime(2026, 12, 17, 12), "result": "Failed", "count": 2},
        {"bucket": datetime(2026, 12, 17, 12), "result": "Succeeded", "count": 1},
        {"bucket": datetime(2026, 12, 17, 13), "result": "Succeeded", "count": 1},
    ]
