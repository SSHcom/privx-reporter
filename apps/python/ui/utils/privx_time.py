from __future__ import annotations

from typing import TYPE_CHECKING

from lib.utils.date import parse_iso_timestamp

if TYPE_CHECKING:
    from datetime import datetime


def parse_privx_time(value: str | None) -> datetime | None:
    """Parse a PrivX timestamp. PrivX uses year 0001 for times that are not set."""
    if not value or value.startswith("0001-"):
        return None
    return parse_iso_timestamp(value)
