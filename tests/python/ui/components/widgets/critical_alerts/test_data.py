"""Database test for the critical alerts widget query."""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.audit_event import AuditEventTable
from ui.components.widgets.critical_alerts import data as alerts_data

# Test container from docker-compose-test.yml.
TEST_DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5446/reporter_test"

START = datetime(2026, 12, 17, 12)
END = datetime(2026, 12, 17, 13)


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


def _insert(connection: Connection, events: list[tuple[datetime, str, dict[str, Any]]]) -> None:
    connection.execute(
        AuditEventTable.insert(),
        [
            {
                "timestamp": timestamp,
                "record_id": str(index),
                "event_id": event_id,
                "event_name": f"Event-{event_id}",
                "data": {"message": {"instanceName": "node", "severity": "1", **message}},
            }
            for index, (timestamp, event_id, message) in enumerate(events)
        ],
    )


@pytest.mark.database
def test_query_alerts_groups_by_host_with_latest_detail(connection: Connection) -> None:
    _insert(
        connection,
        [
            (datetime(2026, 12, 17, 11, 59), "1706", {"hostID": "h1", "error": "before window"}),
            (datetime(2026, 12, 17, 12, 0), "1706", {"hostID": "h1", "connectionID": "c1", "error": "old"}),
            (datetime(2026, 12, 17, 12, 20), "1706", {"hostID": "h1", "connectionID": "c2", "error": "new"}),
            (datetime(2026, 12, 17, 12, 30), "1707", {"hostID": "h1"}),  # not an alert code
            (datetime(2026, 12, 17, 13, 1), "1706", {"hostID": "h1", "error": "after window"}),
        ],
    )

    rows, total = alerts_data._query_alerts(connection, START, END)

    assert total == 1
    assert rows == [
        {
            "Last (UTC)": "2026-12-17 12:20:00",
            "Severity": "Alert",
            "Server": "node",
            "Event": "Event-1706 (1706)",
            "Subject": "h1",
            "Detail": "new",
            "Times": 2,
            "First (UTC)": "2026-12-17 12:00:00",
        }
    ]


@pytest.mark.database
@pytest.mark.parametrize(
    ("event_id", "message", "subject", "detail"),
    [
        ("1301", {"path": "/var", "used": "96%"}, "/var", "96% used"),
        ("405", {"username": "u1", "remoteAddress": "192.0.2.1"}, "u1", "from 192.0.2.1"),
        (
            "1001",
            {"connectionID": "c1", "message": "Failed to open trail", "error": "file is missing"},
            "c1",
            "Failed to open trail: file is missing",
        ),
        (
            "1",
            {"error": "Bad certificate", "subject": "CN=a", "notAfter": "2026-01-01"},
            "-",
            "Bad certificate subject=CN=a expired 2026-01-01",
        ),
        ("2308", {"hostID": ""}, "-", "-"),
    ],
)
def test_query_alerts_subject_and_detail(
    connection: Connection, event_id: str, message: dict[str, Any], subject: str, detail: str
) -> None:
    _insert(connection, [(START, event_id, message)])

    rows, _ = alerts_data._query_alerts(connection, START, END)

    assert [(row["Subject"], row["Detail"]) for row in rows] == [(subject, detail)]


@pytest.mark.database
def test_query_alerts_sorts_by_severity_then_latest_and_limits(connection: Connection) -> None:
    _insert(
        connection,
        [
            (datetime(2026, 12, 17, 12, 50), "0", {"severity": "2", "error": "license"}),
            (datetime(2026, 12, 17, 12, 10), "1706", {"error": "first"}),  # no subject: grouped by error
            (datetime(2026, 12, 17, 12, 20), "1706", {"error": "second"}),
        ],
    )

    rows, _ = alerts_data._query_alerts(connection, START, END)
    limited, total = alerts_data._query_alerts(connection, START, END, limit=1)

    assert [(row["Severity"], row["Detail"]) for row in rows] == [
        ("Alert", "second"),
        ("Alert", "first"),
        ("Critical", "license"),
    ]
    assert limited == rows[:1]
    assert total == 3
