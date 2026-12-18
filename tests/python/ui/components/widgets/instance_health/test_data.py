"""Unit tests for the instance health rules."""

from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from ui.components.widgets.instance_health import data as health_data

NOW = datetime(2026, 12, 18, 12, tzinfo=UTC)


def _component(component_type: str = "MICROSERVICE", **overrides: str) -> dict[str, Any]:
    is_service = component_type == "MICROSERVICE"
    free_disk = overrides.pop("free_disk", None)
    return {
        "component_name": overrides.pop("name", "AUTH"),
        "component_type": component_type,
        "created": overrides.pop("created", "2026-12-18T11:59:30.1234567Z"),
        "status": {
            "status": "RUNNING",
            "version": "46.0-43461 (f50c2b3d)",
            "start_time": "2026-12-08T14:13:41.549176955Z" if is_service else "0001-01-01T00:00:00Z",
            "status_details": [{"k": "Free disk space for /", "v": free_disk}] if free_disk else [],
            **overrides,
        },
    }


def _row(*components: dict[str, Any]) -> dict[str, Any]:
    return health_data._health_row("host", list(components), NOW)


@pytest.mark.unit
def test_healthy_server() -> None:
    assert _row(_component()) == {
        "Status": health_data.GREEN,
        "Host": "host",
        "Reason": "All components running",
        "Disk used": "-",
        "Version": "46.0-43461",
        "Last seen (UTC)": "2026-12-18 11:59:30",
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    ("component", "status", "reason"),
    [
        (_component(status="STOPPED"), health_data.RED, "Not running: AUTH (STOPPED)"),
        (_component(created="2026-12-18T11:49:59Z"), health_data.RED, "Not reported for 10 minutes: AUTH"),
        (_component(created="2026-12-18T11:50:00Z"), health_data.GREEN, "All components running"),
        (_component(start_time="2026-12-17T12:00:01Z"), health_data.YELLOW, "Started in the last 24 hours: AUTH"),
        (_component(start_time="2026-12-17T12:00:00Z"), health_data.GREEN, "All components running"),
        (_component("CARRIER", status="STOPPED"), health_data.YELLOW, "Not running: AUTH (STOPPED)"),
        (_component("ICAP", created="2026-12-18T11:00:00Z"), health_data.YELLOW, "Not reported for 10 minutes: AUTH"),
        (_component("EXTENDER", free_disk="9.2 GB (21 %)"), health_data.GREEN, "All components running"),
        (_component("EXTENDER", free_disk="9.2 GB (20 %)"), health_data.YELLOW, "Disk 80% used"),
        (_component("EXTENDER", free_disk="0.2 GB (5 %)"), health_data.RED, "Disk 95% used"),
    ],
)
def test_health_rules(component: dict[str, Any], status: str, reason: str) -> None:
    row = _row(component)

    assert (row["Status"], row["Reason"]) == (status, reason)


@pytest.mark.unit
def test_worst_problem_decides_status_and_is_listed_first() -> None:
    row = _row(_component(start_time="2026-12-18T11:00:00Z"), _component(name="VAULT", status="STOPPED"))

    assert row["Status"] == health_data.RED
    assert row["Reason"] == "Not running: VAULT (STOPPED); Started in the last 24 hours: AUTH"


@pytest.mark.unit
def test_rows_are_sorted_by_status() -> None:
    hosts = {
        "a-green": [_component()],
        "b-yellow": [_component("CARRIER", status="STOPPED")],
        "c-red": [_component(status="STOPPED")],
    }

    assert [row["Host"] for row in health_data._health_rows(hosts, NOW)] == ["c-red", "b-yellow", "a-green"]


@pytest.fixture
def clear_cache() -> Iterator[None]:
    health_data.fetch_data.clear()
    yield
    health_data.fetch_data.clear()


@pytest.mark.unit
@pytest.mark.usefixtures("clear_cache")
def test_fetch_data_explains_missing_permission() -> None:
    response = SimpleNamespace(status=403, ok=False, data={})
    api = SimpleNamespace(get_privx_components_status=lambda: response)

    with patch.object(health_data, "get_cached_privx_client", return_value=api):
        assert "403" in health_data.fetch_data()["error"]


@pytest.mark.unit
@pytest.mark.usefixtures("clear_cache")
def test_fetch_data_survives_client_exit() -> None:
    with patch.object(health_data, "get_cached_privx_client", side_effect=SystemExit(1)):
        assert "could not be loaded" in health_data.fetch_data()["error"]
