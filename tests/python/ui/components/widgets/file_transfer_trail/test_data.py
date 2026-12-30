"""Database test for the file transfer trail widget query."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.file_transfer_trail import data as trail_data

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
def test_query_transfers_returns_latest_in_window(connection: Connection) -> None:
    message = {
        "username": "alice@example.test",
        "path": "/tmp/a.txt",
        "targetUsername": "root",
        "hostAddress": "10.0.0.1:22",
    }
    events = [
        (datetime(2026, 12, 17, 11, 59), "320", message),  # before the window
        (datetime(2026, 12, 17, 12, 0), "321", message),  # beyond the limit
        (datetime(2026, 12, 17, 12, 10), "342", {}),
        (datetime(2026, 12, 17, 12, 20), "320", message),
        (datetime(2026, 12, 17, 12, 30), "304", message),  # not a file transfer
        (datetime(2026, 12, 17, 13, 1), "320", message),  # after the window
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

    rows = trail_data._query_transfers(connection, datetime(2026, 12, 17, 12), datetime(2026, 12, 17, 13), limit=2)

    assert rows == [
        {
            "Time (UTC)": "2026-12-17 12:20:00",
            "Who": "alice@example.test",
            "File name": "/tmp/a.txt",
            "Target account@Host": "root@10.0.0.1:22",
            "Status": "Uploaded",
        },
        {
            "Time (UTC)": "2026-12-17 12:10:00",
            "Who": "-",
            "File name": "-",
            "Target account@Host": "-@-",
            "Status": "Upload blocked (ICAP)",
        },
    ]
