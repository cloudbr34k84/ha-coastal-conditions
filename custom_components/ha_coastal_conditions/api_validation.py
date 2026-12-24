"""Validate Open-Meteo responses shared by config flow and coordinator."""

from __future__ import annotations

from math import isfinite
from typing import Any

from .const import CURRENT_VARIABLES

# These measurements can legitimately be below zero. All other requested
# variables are heights, periods, speed magnitudes or compass bearings.
SIGNED_VARIABLES = {
    "sea_level_height_msl",
    "sea_surface_temperature",
    "invert_barometer_height",
}


class MarineResponseError(ValueError):
    """The provider returned an unusable marine response."""

    def __init__(self, error_key: str, message: str) -> None:
        super().__init__(message)
        self.error_key = error_key


def normalise_reading(variable: str, value: Any) -> int | float | None:
    """Keep valid numeric readings; represent missing or invalid values as null."""
    # JSON booleans are not measurements, despite bool being an int subclass.
    if type(value) not in (int, float):
        return None
    try:
        if not isfinite(value):
            return None
    except OverflowError:
        # An arbitrarily large JSON integer cannot be used as a float.
        return None

    # Daily fields use max/dominant suffixes but share current/hourly units.
    base = variable.removesuffix("_max").removesuffix("_dominant")
    if base.endswith("_direction"):
        return value if 0 <= value <= 360 else None
    if base not in SIGNED_VARIABLES and value < 0:
        return None
    return value


def validate_current_response(payload: Any) -> dict[str, Any]:
    """Return a cleaned copy of current data or a classified response error."""
    if not isinstance(payload, dict):
        raise MarineResponseError(
            "cannot_connect", "Open-Meteo response was not a JSON object"
        )
    if payload.get("error"):
        raise MarineResponseError(
            "no_marine_data",
            f"Open-Meteo reported an error: {payload.get('reason', 'unknown error')}",
        )
    current = payload.get("current")
    if not isinstance(current, dict):
        raise MarineResponseError(
            "no_marine_data", "Open-Meteo response did not contain 'current' data"
        )

    # Retain provider metadata and missing-versus-null keys without mutating
    # the original payload. Only requested measurements establish validity.
    cleaned = dict(current)
    for variable in CURRENT_VARIABLES:
        if variable in cleaned:
            cleaned[variable] = normalise_reading(variable, cleaned[variable])

    if not any(cleaned.get(variable) is not None for variable in CURRENT_VARIABLES):
        raise MarineResponseError(
            "no_marine_data",
            "Open-Meteo response did not contain usable current marine data",
        )
    return cleaned
