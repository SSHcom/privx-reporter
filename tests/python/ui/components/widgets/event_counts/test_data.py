"""Database test for the shared event counts query."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.event_counts import data as event_counts_data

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
def test_query_counts_per_code(connection: Connection) -> None:
    events = [
        (datetime(2026, 12, 17, 11, 59), "320"),  # before the window
        (datetime(2026, 12, 17, 12, 0), "320"),
        (datetime(2026, 12, 17, 12, 30), "320"),
        (datetime(2026, 12, 17, 13, 0), "343"),
        (datetime(2026, 12, 17, 12, 30), "304"),  # not a requested code
        (datetime(2026, 12, 17, 13, 1), "343"),  # after the window
    ]
    connection.execute(
        AuditEventTable.insert(),
        [
            {"timestamp": timestamp, "record_id": str(index), "event_id": event_id, "event_name": "", "data": {}}
            for index, (timestamp, event_id) in enumerate(events)
        ],
    )

    totals = event_counts_data._query_counts(
        connection, (320, 321, 343), datetime(2026, 12, 17, 12), datetime(2026, 12, 17, 13)
    )

    # Codes without events are included as 0.
    assert totals == {320: 2, 321: 0, 343: 1}
