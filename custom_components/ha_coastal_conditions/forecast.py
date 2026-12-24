"""Validate and order Open-Meteo forecast timestamps without shifting readings."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, timezone
import re
from typing import Any

# The requested API format is ISO 8601, not Unix time, compact dates or week dates.
HOURLY_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]"
    r"(?::[0-5][0-9](?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?"
)


def parse_forecast_timestamp(
    value: Any, time_key: str, utc_offset_seconds: Any = 0
) -> datetime | None:
    """Return a UTC ordering key for a valid provider date or hourly time.

    Open-Meteo uses the response's fixed utc_offset_seconds for naive ISO times,
    including across DST changes. Explicit timestamp offsets are self-contained.
    An unknown/invalid offset cannot establish an instant for a naive hour.
    """
    if not isinstance(value, str):
        return None
    try:
        if time_key == "date":
            day = date.fromisoformat(value)
            if day.isoformat() != value:
                return None
            return datetime.combine(day, time(), tzinfo=UTC)
        if not HOURLY_TIME.fullmatch(value):
            return None
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            if type(utc_offset_seconds) is not int or not -86400 < utc_offset_seconds < 86400:
                return None
            stamp = stamp.replace(tzinfo=timezone(timedelta(seconds=utc_offset_seconds)))
        return stamp.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def ordered_forecast(
    rows: list[dict], time_key: str, utc_offset_seconds: Any = 0
) -> list[tuple[datetime, dict]]:
    """Keep the first row per valid instant, sorted with original values intact."""
    unique: dict[datetime, dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamp = parse_forecast_timestamp(row.get(time_key), time_key, utc_offset_seconds)
        if stamp is not None:
            unique.setdefault(stamp, row)
    return sorted(unique.items())
