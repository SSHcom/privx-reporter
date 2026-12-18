"""Unit tests for the license widget data."""

from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from ui.components.widgets.license import data as license_data

NOW = datetime(2026, 12, 18, 12, tzinfo=UTC)
LICENSE = {
    "license_status": "VALID",
    "license_message": "",
    "expiry_date": "2027-02-17T08:04:01.059Z",
    "last_refreshed_date": "2026-12-18T08:14:30.097Z",
    "isoffline": False,
    "users_in_use": 216,
    "max_users": 1000,
    "hosts_in_use": 51,
    "max_hosts": -1,
    "license_code": "secret-code",
    "serial_number": "secret-serial",
    "customer": "secret-customer",
}


@pytest.fixture(autouse=True)
def clear_cache() -> Iterator[None]:
    license_data.fetch_data.clear()
    yield
    license_data.fetch_data.clear()


def _fetch(status: int, data: dict[str, Any]) -> dict[str, Any]:
    response = SimpleNamespace(status=status, ok=status == 200, data=data)
    api = SimpleNamespace(get_license=lambda: response)
    with patch.object(license_data, "get_cached_privx_client", return_value=api):
        result: dict[str, Any] = license_data.fetch_data()
    return result


@pytest.mark.unit
def test_license_fields() -> None:
    assert license_data._license_fields(LICENSE, NOW) == {
        "status": "VALID",
        "message": "",
        "expires": "2027-02-17",
        "days_left": 60,
        "users": "216 / 1000",
        "hosts": "51 / unlimited",
        "last_refresh": "2026-12-18 08:14",
        "offline": False,
        "stale": False,
    }


@pytest.mark.unit
def test_fetched_data_never_contains_secrets() -> None:
    result = _fetch(200, LICENSE)

    assert result["status"] == "VALID"
    assert "secret" not in str(result)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("overrides", "stale"),
    [
        ({"last_refreshed_date": "2026-12-17T22:59:59Z"}, True),
        ({"last_refreshed_date": "2026-12-17T23:00:00Z"}, False),
        ({"last_refreshed_date": "0001-01-01T00:00:00Z"}, True),
        ({"last_refreshed_date": "2026-01-01T00:00:00Z", "isoffline": True}, False),
    ],
)
def test_stale_license(overrides: dict[str, Any], stale: bool) -> None:
    assert license_data._license_fields({**LICENSE, **overrides}, NOW)["stale"] is stale


@pytest.mark.unit
def test_expired_license_has_negative_days_left() -> None:
    fields = license_data._license_fields({**LICENSE, "expiry_date": "2026-12-18T11:00:00Z"}, NOW)

    assert fields["days_left"] == -1


@pytest.mark.unit
def test_missing_permission_is_named() -> None:
    assert "licenses-manage" in _fetch(403, {})["error"]
