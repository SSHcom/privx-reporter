"""Database test for the logins widget query."""

from collections.abc import Iterator
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from lib.database.models.sync.login_summary import LoginSummaryTable
from ui.components.widgets.logins import data as logins_data

# Test container from docker-compose-test.yml.
TEST_DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5446/reporter_test"


@pytest.fixture
def connection() -> Iterator[Connection]:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as sql_connection:
        # A temporary table hides a migrated login_summary and is dropped with the connection.
        sql_connection.execute(
            text(
                "CREATE TEMP TABLE login_summary "
                "(timestamp timestamp PRIMARY KEY, last_synced timestamp, people jsonb, api_clients jsonb)"
            )
        )
        yield sql_connection
    engine.dispose()


@pytest.mark.database
def test_query_logins_counts_from_start_quarter(connection: Connection) -> None:
    connection.execute(
        LoginSummaryTable.insert(),
        [
            {
                "timestamp": datetime(2026, 12, 17, 12),
                "last_synced": datetime(2026, 12, 17, 13, 59),
                # Quarter 6 starts at 13:15 and is before the window, quarter 7 starts at 13:30.
                "people": {"u1": {"6": 5, "7": 2}, "u2": {"6": 1}},
                "api_clients": {},
            },
            {
                "timestamp": datetime(2026, 12, 17, 14),
                "last_synced": datetime(2026, 12, 17, 14, 20),
                "people": {"u1": {"1": 1}, "u3": {"2": 3}},
                "api_clients": {"c1": {"1": 10, "2": 20}},
            },
        ],
    )

    result = logins_data._query_logins(connection, datetime(2026, 12, 17, 13, 30), timedelta(hours=1))

    assert sorted(result["rows"], key=lambda row: (row["kind"], row["bucket"])) == [
        {"bucket": datetime(2026, 12, 17, 14), "kind": "API clients", "count": 30},
        {"bucket": datetime(2026, 12, 17, 13), "kind": "People", "count": 2},
        {"bucket": datetime(2026, 12, 17, 14), "kind": "People", "count": 4},
    ]
    assert result["unique"] == {"People": 2, "API clients": 1}


@pytest.mark.database
def test_query_logins_without_rows(connection: Connection) -> None:
    result = logins_data._query_logins(connection, datetime(2026, 12, 17, 13, 30), timedelta(hours=1))

    assert result == {"rows": [], "unique": {"People": 0, "API clients": 0}}
