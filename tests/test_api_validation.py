"""Validate numeric marine inputs independently of Home Assistant and HTTP."""

import pytest

from custom_components.ha_coastal_conditions.api_validation import (
    MarineResponseError, normalise_reading, validate_current_response,
)


@pytest.mark.parametrize("key,value,expected", [
    ("wave_height", 0, 0),
    ("wave_height", 1.4, 1.4),
    ("wave_height", None, None),
    ("wave_height", True, None),
    ("wave_height", False, None),
    ("wave_height", "1.4", None),
    ("wave_height", [], None),
    ("wave_height", {}, None),
    ("wave_height", float("nan"), None),
    ("wave_height", float("inf"), None),
    ("wave_height", float("-inf"), None),
    ("wave_height", 10 ** 400, None),
    ("wave_height", -1, None),
    ("wave_period", -1, None),
    ("wind_wave_peak_period", 0, 0),
    ("ocean_current_velocity", -0.1, None),
    ("sea_level_height_msl", -0.2, -0.2),
    ("sea_surface_temperature", -1.5, -1.5),
    ("invert_barometer_height", -0.1, -0.1),
    ("wave_direction", 0, 0),
    ("wave_direction", 360, 360),
    ("wave_direction", -1, None),
    ("wave_direction", 361, None),
    ("wave_height_max", -1, None),
    ("wave_period_max", 12, 12),
    ("wave_direction_dominant", 90, 90),
    ("wave_direction_dominant", 361, None),
])
def test_normalise_reading(key, value, expected):
    assert normalise_reading(key, value) == expected


@pytest.mark.parametrize("payload,error_key", [
    (None, "cannot_connect"),
    ([], "cannot_connect"),
    ("not an object", "cannot_connect"),
    ({"error": True}, "no_marine_data"),
    ({"error": True, "current": {"wave_height": 1}}, "no_marine_data"),
    ({}, "no_marine_data"),
    ({"current": []}, "no_marine_data"),
    ({"current": {}}, "no_marine_data"),
    ({"current": {"time": "2026-12-21T00:00", "interval": 900}}, "no_marine_data"),
    ({"current": {"wave_height": None, "wave_period": None}}, "no_marine_data"),
    ({"current": {"wave_height": "0", "wave_direction": False}}, "no_marine_data"),
    ({"current": {"other": 1}, "hourly": {"wave_height": [1.4]}}, "no_marine_data"),
])
def test_reject_unusable_responses(payload, error_key):
    with pytest.raises(MarineResponseError) as err:
        validate_current_response(payload)
    assert err.value.error_key == error_key


@pytest.mark.parametrize("current,expected", [
    ({"wave_height": 0}, {"wave_height": 0}),
    ({"sea_level_height_msl": -0.2}, {"sea_level_height_msl": -0.2}),
    ({"wave_direction": 0}, {"wave_direction": 0}),
    ({"error": None, "wave_period": 0, "wave_height": None},
     {"error": None, "wave_period": 0, "wave_height": None}),
    ({"wave_height": 1.4, "wave_direction": "bad", "interval": 900},
     {"wave_height": 1.4, "wave_direction": None, "interval": 900}),
])
def test_valid_partial_current_is_copied(current, expected):
    original = dict(current)
    clean = validate_current_response({"current": current})
    assert clean == expected
    assert clean is not current
    assert current == original
