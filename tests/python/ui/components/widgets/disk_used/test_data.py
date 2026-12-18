"""Database test for the disk used widget query."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.disk_used import data as disk_data

# Test container from docker-compose-test.yml.
TEST_DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5446/reporter_test"

START = datetime(2026, 12, 17, 12)
END = datetime(2026, 12, 17, 15)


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
def test_query_disk_used_latest_per_server_and_path(connection: Connection) -> None:
    readings = [
        (datetime(2026, 12, 17, 11, 59), "1301", "node1", "/old", "99%"),  # before the period
        (datetime(2026, 12, 17, 13), "1301", "node1", "/", "96%"),  # replaced by the next reading
        (datetime(2026, 12, 17, 14), "1301", "node1", "/", "79%"),
        (datetime(2026, 12, 17, 14), "1301", "node1", "/var", "80%"),
        (datetime(2026, 12, 17, 14), "1301", "node2", "/", "95%"),
        (datetime(2026, 12, 17, 14), "1301", "node2", "/tmp", "full"),  # not a number
        (datetime(2026, 12, 17, 14), "1706", "node3", "/", "99%"),  # another event
        (datetime(2026, 12, 17, 15, 1), "1301", "node1", "/", "99%"),  # after the period
    ]
    connection.execute(
        AuditEventTable.insert(),
        [
            {
                "timestamp": timestamp,
                "record_id": str(index),
                "event_id": event_id,
                "event_name": "",
                "data": {"message": {"instanceName": server, "path": path, "used": used}},
            }
            for index, (timestamp, event_id, server, path, used) in enumerate(readings)
        ],
    )

    rows = disk_data._query_disk_used(connection, START, END)

    assert [(row["Status"], row["Server"], row["Path"], row["Used"]) for row in rows] == [
        ("Critical", "node2", "/", "95%"),
        ("Warning", "node1", "/var", "80%"),
        ("OK", "node1", "/", "79%"),
        ("Unknown", "node2", "/tmp", "full"),
    ]
    assert rows[0]["Reading (UTC)"] == "2026-12-17 14:00:00"
