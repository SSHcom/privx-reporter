"""Database test for the connection outcomes widget query."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.connection_outcomes import data as outcomes_data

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
def test_query_outcomes_counts_per_outcome(connection: Connection) -> None:
    inside = datetime(2026, 12, 17, 12, 30)
    events = [
        (inside, "301", {"service_name": "SSH-PROXY"}),
        (inside, "301", {"service_name": "RDP-PROXY"}),
        (inside, "303", {"service_name": "SSH-PROXY"}),
        (inside, "304", {"service_name": "SSH-MITM"}),
        (inside, "304", {"service_name": "SSH-MITM"}),
        (inside, "304", {"service_name": "SSH-MITM"}),
        (inside, "304", {"service_name": "RDP-PROXY"}),
        (inside, "304", {}),  # no service name
        (inside, "900", {}),
        (inside, "1706", {}),  # not a connection event
        (datetime(2026, 12, 17, 11, 59), "301", {}),  # before the window
        (datetime(2026, 12, 17, 13, 1), "301", {}),  # after the window
    ]
    connection.execute(
        AuditEventTable.insert(),
        [
            {"timestamp": timestamp, "record_id": str(index), "event_id": event_id, "event_name": "", "data": data}
            for index, (timestamp, event_id, data) in enumerate(events)
        ],
    )

    totals = outcomes_data._query_outcomes(connection, datetime(2026, 12, 17, 12), datetime(2026, 12, 17, 13))

    assert totals == {
        "Authenticated": 2,
        "Closed": 1,
        "Terminated": 1,
        "Failed (SSH-MITM)": 3,
        "Failed (other)": 2,
    }
