"""Missing wind must not become measured calm water in derived conditions."""

from copy import deepcopy

import pytest

from homeassistant.const import STATE_UNKNOWN

from custom_components.ha_coastal_conditions.surf_score import (
    DEFAULT_SURF_OPTIONS, best_upcoming_window, score_conditions,
)
from tests.test_sensor import entity_id

MISSING = object()
INVALID_WIND = [
    pytest.param(MISSING, id="missing"),
    pytest.param(None, id="null"),
    pytest.param(True, id="true"),
    pytest.param(False, id="false-is-not-zero"),
    pytest.param("0", id="numeric-string"),
    pytest.param("bad", id="string"),
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="infinity"),
    pytest.param(float("-inf"), id="negative-infinity"),
    pytest.param(-1, id="negative"),
    pytest.param(10 ** 400, id="overflowing-integer"),
    pytest.param([], id="list"),
    pytest.param({}, id="object"),
]
BASE = {
    "wave_height": 1.4, "swell_wave_height": 1.2,
    "swell_wave_period": 14.0, "wind_wave_height": 0.12,
}


def with_wind(readings, value):
    result = dict(readings)
    if value is MISSING:
        result.pop("wind_wave_height", None)
    else:
        result["wind_wave_height"] = value
    return result


@pytest.mark.parametrize("value", INVALID_WIND)
def test_missing_or_invalid_wind_cannot_score_or_recommend(value):
    readings = with_wind(BASE, value)
    before = dict(readings)
    assert score_conditions(readings, DEFAULT_SURF_OPTIONS) == ("poor", 0.0, False)
    assert best_upcoming_window(
        [{**readings, "datetime": "2026-12-24T12:00"}], DEFAULT_SURF_OPTIONS,
    ) == []
    assert readings == before


@pytest.mark.parametrize("value", [0, 0.0, -0.0], ids=["integer-zero", "float-zero", "negative-zero"])
def test_measured_zero_wind_remains_valid(value):
    readings = with_wind(BASE, value)
    assert score_conditions(readings, DEFAULT_SURF_OPTIONS) == ("epic", 100.0, True)
    assert best_upcoming_window(
        [{**readings, "datetime": "2026-12-24T12:00"}], DEFAULT_SURF_OPTIONS,
    ) == [{"datetime": "2026-12-24T12:00", "rating": "epic", "score": 100.0}]


@pytest.mark.parametrize("value", INVALID_WIND)
async def test_current_invalid_wind_and_recovery(hass, loaded_entry, http, marine_payload, value):
    coordinator = loaded_entry.runtime_data
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    rating_id = entity_id(hass, "sensor", "surf_rating")
    wind_id = entity_id(hass, "sensor", "wind_wave_height")
    height_id = entity_id(hass, "sensor", "wave_height")
    payload = deepcopy(marine_payload)
    http[1].json.side_effect = None
    http[1].json.return_value = payload

    # Establish a measured off state before the invalid reading arrives.
    payload["current"] = with_wind(payload["current"], 1.2)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(good_id).state == "off"

    payload["current"] = with_wind(payload["current"], value)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert hass.states.get(wind_id).state == STATE_UNKNOWN
    assert float(hass.states.get(height_id).state) == pytest.approx(1.4)
    assert hass.states.get(good_id).state == "off"
    assert hass.states.get(good_id).attributes["score"] == 0.0
    assert hass.states.get(good_id).attributes["rating"] == "poor"
    assert hass.states.get(rating_id).state == "poor"
    assert hass.states.get(rating_id).attributes["score"] == 0.0
    # Valid forecast readings remain independent of missing current wind.
    assert len(hass.states.get(rating_id).attributes["next_good_window"]) == 3

    for wind, expected_score in [(0, 100.0), (0.0, 100.0), (-0.0, 100.0), (0.12, 97.5)]:
        payload["current"] = with_wind(payload["current"], wind)
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.last_update_success
        assert float(hass.states.get(wind_id).state) == pytest.approx(wind)
        assert hass.states.get(good_id).state == "on"
        assert hass.states.get(good_id).attributes["score"] == expected_score
        assert hass.states.get(rating_id).state == "epic"
        assert hass.states.get(rating_id).attributes["score"] == expected_score
        assert loaded_entry.runtime_data is coordinator


@pytest.mark.parametrize("value", INVALID_WIND)
async def test_forecast_invalid_wind_and_recovery(hass, loaded_entry, http, marine_payload, value):
    coordinator = loaded_entry.runtime_data
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    rating_id = entity_id(hass, "sensor", "surf_rating")
    wind_id = entity_id(hass, "sensor", "wind_wave_height")
    payload = deepcopy(marine_payload)
    row = with_wind(BASE, value)
    payload["hourly"] = {
        "time": ["2026-12-24T12:00"], **{key: [item] for key, item in row.items()},
    }
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert coordinator.data["hourly_forecast"][0].get("wind_wave_height") is None
    assert hass.states.get(rating_id).attributes["next_good_window"] == []
    assert hass.states.get(wind_id).attributes["hourly_forecast"] == [
        {"datetime": "2026-12-24T12:00", "wind_wave_height": None},
    ]
    # Invalid forecast wind does not discard valid current conditions.
    assert hass.states.get(good_id).state == "on"
    assert hass.states.get(rating_id).state == "epic"

    # Keep the invalid first hour and add measured calm/nonzero hours.
    payload["hourly"] = {
        "time": ["2026-12-24T12:00", "2026-12-24T13:00", "2026-12-24T14:00"],
        **{key: [item, item, item] for key, item in BASE.items() if key != "wind_wave_height"},
        "wind_wave_height": [None, 0.0, 0.12],
    }
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert hass.states.get(rating_id).attributes["next_good_window"] == [
        {"datetime": "2026-12-24T13:00", "rating": "epic", "score": 100.0},
        {"datetime": "2026-12-24T14:00", "rating": "epic", "score": 97.5},
    ]
    assert [row["wind_wave_height"] for row in
            hass.states.get(wind_id).attributes["hourly_forecast"]] == [None, 0.0, 0.12]
