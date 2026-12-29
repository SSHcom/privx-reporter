"""Database test for the password rotation failed trail widget query."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.password_rotation_failed_trail import data as trail_data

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
def test_query_failures_returns_latest_in_window(connection: Connection) -> None:
    host_account = {"principal": "admin", "hostID": "host-1", "error": "timeout"}
    directory_account = {"account-username": "bob", "target-domain-name": "Lab"}
    events = [
        (datetime(2026, 12, 17, 11, 59), "1706", host_account),  # before the window
        (datetime(2026, 12, 17, 12, 0), "1706", host_account),  # beyond the limit
        (datetime(2026, 12, 17, 12, 10), "1706", directory_account),
        (datetime(2026, 12, 17, 12, 20), "1706", host_account),
        (datetime(2026, 12, 17, 12, 30), "1707", directory_account),  # succeeded
        (datetime(2026, 12, 17, 13, 1), "1706", host_account),  # after the window
    ]
    connection.execute(
        AuditEventTable.insert(),
        [
            {
                "timestamp": timestamp,
                "record_id": str(index),
                "event_id": event_id,
                "event_name": "",
                "data": {"message": fields},
            }
            for index, (timestamp, event_id, fields) in enumerate(events)
        ],
    )

    rows = trail_data._query_failures(connection, datetime(2026, 12, 17, 12), datetime(2026, 12, 17, 13), limit=2)

    assert rows == [
        {"Time (UTC)": "2026-12-17 12:20:00", "Account": "admin (host-1)", "Status": "Failed: timeout"},
        {"Time (UTC)": "2026-12-17 12:10:00", "Account": "bob (Lab)", "Status": "Failed"},
    ]
