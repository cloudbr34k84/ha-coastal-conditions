"""Marine HTTP contract and resilience tests."""

from copy import deepcopy
from datetime import timedelta
from json import JSONDecodeError

import aiohttp
import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util

from custom_components.ha_coastal_conditions.const import (
    API_TIMEOUT, API_URL, CURRENT_VARIABLES, DAILY_VARIABLES,
    DEFAULT_SCAN_INTERVAL, HOURLY_VARIABLES,
)
from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from tests.conftest import LAT, LON, READINGS
from tests.ha_compat import async_fire_time_changed
from tests.test_sensor import entity_id


async def test_request_and_forecast(hass, entry, http, marine_payload):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    actual = await coordinator._async_update_data()
    session, _response = http
    session.get.assert_called_once()
    assert session.get.call_args.args == (API_URL,)
    assert session.get.call_args.kwargs["timeout"].total == API_TIMEOUT
    assert session.get.call_args.kwargs["params"] == {
        "latitude": LAT, "longitude": LON,
        "current": ",".join(CURRENT_VARIABLES),
        "daily": ",".join(DAILY_VARIABLES),
        "hourly": ",".join(HOURLY_VARIABLES),
        "forecast_days": 7, "forecast_hours": 24,
        "timezone": "auto", "models": "best_match",
    }
    assert coordinator.update_interval == timedelta(minutes=30)
    assert coordinator.update_interval == DEFAULT_SCAN_INTERVAL
    assert {key: actual[key] for key in READINGS} == READINGS
    assert actual["timezone"] == "Australia/Brisbane"
    assert len(actual["daily_forecast"]) == 7
    assert len(actual["hourly_forecast"]) == 24
    assert actual["daily_forecast"][0] == {
        "date": "2026-12-21",
        **{key: marine_payload["daily"][key][0] for key in DAILY_VARIABLES},
    }
    assert actual["hourly_forecast"][-1] == {
        "datetime": "2026-12-21T23:00", **READINGS,
    }


@pytest.mark.parametrize("kind,message", [
    ("429", "rate limit"), ("timeout", "Timed out"), ("client", "Error communicating"),
    ("json_content_type", "Error communicating"),
    ("error_body", "No marine cells"), ("error_no_reason", "unknown error"),
    ("missing_current", "did not contain"), ("null_current", "did not contain"),
    ("list_current", "did not contain"),
    ("json_decode", "malformed JSON"), ("unicode_decode", "malformed JSON"),
    ("top_level_list", "not a JSON object"), ("top_level_null", "not a JSON object"),
    ("top_level_string", "not a JSON object"),
    ("empty_current", "usable current marine data"),
    ("all_null", "usable current marine data"),
    ("invalid_current", "usable current marine data"),
    ("metadata_only", "usable current marine data"),
])
async def test_update_failure(hass, entry, http, kind, message):
    session, response = http
    if kind == "429":
        response.status = 429
    elif kind == "timeout":
        session.get.return_value.__aenter__.side_effect = TimeoutError("timeout")
    elif kind == "client":
        response.raise_for_status.side_effect = aiohttp.ClientError("503")
    elif kind == "json_content_type":
        response.json.side_effect = aiohttp.ClientError("bad content type")
    elif kind == "json_decode":
        response.json.side_effect = JSONDecodeError("Invalid JSON", "<html>", 0)
    elif kind == "unicode_decode":
        response.json.side_effect = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
    else:
        response.json.side_effect = None
        response.json.return_value = {
            "error_body": {"error": True, "reason": "No marine cells"},
            "error_no_reason": {"error": True},
            "missing_current": {},
            "null_current": {"current": None},
            "list_current": {"current": []},
            "top_level_list": [],
            "top_level_null": None,
            "top_level_string": "invalid",
            "empty_current": {"current": {}},
            "all_null": {"current": {"wave_height": None, "time": "2026-12-21T00:00"}},
            "invalid_current": {"current": {"wave_height": "1.4", "wave_direction": True}},
            "metadata_only": {"current": {"interval": 900, "other": 1}},
        }[kind]
    coordinator = CoastalConditionsCoordinator(hass, entry)
    with pytest.raises(UpdateFailed, match=message):
        await coordinator._async_update_data()


@pytest.mark.parametrize("block", [None, [], {}, {"time": None}, {"time": "date"}, {"time": []}])
def test_empty_series(block):
    assert CoastalConditionsCoordinator._parse_series(block, ["wave_height"], "date") == []


@pytest.mark.parametrize("time_key", ["date", "datetime"])
def test_ragged_series(time_key):
    times = (["2026-12-31", "2027-01-01", "2027-01-02"] if time_key == "date" else
             ["2026-12-31T23:00", "2027-01-01T00:00", "2027-01-01T01:00"])
    block = {
        "time": times,
        "wave_height": [0.0, None],
        "wave_period": [12, 13, 14, 15],
        "invalid_array": "invalid",
    }
    assert CoastalConditionsCoordinator._parse_series(
        block, ["wave_height", "wave_period", "invalid_array", "missing"], time_key
    ) == [
        {time_key: times[0], "wave_height": 0.0, "wave_period": 12},
        {time_key: times[1], "wave_height": None, "wave_period": 13},
        {time_key: times[2], "wave_period": 14},
    ]


async def test_partial_payload(hass, entry, http):
    response = http[1]
    response.json.side_effect = None
    response.json.return_value = {"current": {"time": "2026-12-20T14:00Z", "wave_height": None, "wave_period": 0}}
    coordinator = CoastalConditionsCoordinator(hass, entry)
    assert await coordinator._async_update_data() == {
        "time": "2026-12-20T14:00Z", "wave_height": None, "wave_period": 0, "timezone": None, "utc_offset_seconds": None,
        "daily_forecast": [], "hourly_forecast": [],
    }


async def test_poll_once_and_recover(hass, loaded_entry, http, marine_payload):
    coordinator = loaded_entry.runtime_data
    session, response = http
    assert session.get.call_count == 1
    assert coordinator.last_update_success
    response.status = 429
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not coordinator.last_update_success
    assert session.get.call_count == 2
    response.status = 200
    updated = deepcopy(marine_payload)
    updated["current"]["wave_height"] = 2.3
    response.json.side_effect = None
    response.json.return_value = updated
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert coordinator.data["wave_height"] == 2.3
    assert session.get.call_count == 3


async def test_scheduled_refresh(hass, loaded_entry, http):
    assert http[0].get.call_count == 1
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=31))
    await hass.async_block_till_done()
    assert http[0].get.call_count == 2

async def test_clean_partial_current_and_forecast(hass, entry, http, freezer):
    freezer.move_to("2026-12-21T00:00Z")
    payload = {
        "utc_offset_seconds": 0,
        "current": {
            "time": "2026-12-21T00:00", "wave_height": -1,
            "wave_direction": "bad", "wave_period": 0,
            "sea_level_height_msl": -0.2, "sea_surface_temperature": -1.5,
            "invert_barometer_height": -0.1, "wind_wave_height": True,
        },
        "daily": {
            "time": ["2026-12-21"],
            "wave_height_max": [-1], "wave_direction_dominant": [361],
            "wave_period_max": [12],
        },
        "hourly": {
            "time": ["2026-12-21T00:00"],
            "wave_height": [0.0], "wave_direction": ["90"],
            "sea_level_height_msl": [-0.3],
        },
    }
    before = deepcopy(payload)
    response = http[1]
    response.json.side_effect = None
    response.json.return_value = payload
    actual = await CoastalConditionsCoordinator(hass, entry)._async_update_data()
    assert actual == {
        "time": "2026-12-21T00:00", "wave_height": None,
        "wave_direction": None, "wave_period": 0,
        "sea_level_height_msl": -0.2, "sea_surface_temperature": -1.5,
        "invert_barometer_height": -0.1, "wind_wave_height": None,
        "timezone": None, "utc_offset_seconds": 0,
        "daily_forecast": [{
            "date": "2026-12-21", "wave_height_max": None,
            "wave_direction_dominant": None, "wave_period_max": 12,
        }],
        "hourly_forecast": [{
            "datetime": "2026-12-21T00:00", "wave_height": 0.0,
            "wave_direction": None, "sea_level_height_msl": -0.3,
        }],
    }
    assert payload == before


@pytest.mark.parametrize("kind", ["empty_current", "json_decode", "top_level_list"])
async def test_invalid_first_refresh_retries(hass, entry, http, kind):
    response = http[1]
    if kind == "json_decode":
        response.json.side_effect = JSONDecodeError("Invalid JSON", "<html>", 0)
    else:
        response.json.side_effect = None
        response.json.return_value = {"current": {}} if kind == "empty_current" else []
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_invalid_refresh_and_partial_then_full_recovery(hass, loaded_entry, http, marine_payload):
    entry = loaded_entry
    coordinator = entry.runtime_data
    height = entity_id(hass, "sensor", "wave_height")
    direction = entity_id(hass, "sensor", "wave_direction_name")
    level = entity_id(hass, "sensor", "sea_level_height_msl")
    response = http[1]
    initial = deepcopy(coordinator.data)
    response.json.side_effect = None
    response.json.return_value = {"current": {"wave_height": None, "wave_direction": "bad"}}
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not coordinator.last_update_success
    assert coordinator.data == initial
    assert hass.states.get(height).state == STATE_UNAVAILABLE
    assert hass.states.get(direction).state == STATE_UNAVAILABLE

    response.json.return_value = {
        "current": {"time": "2026-12-20T14:00Z", "wave_height": 0.0, "wave_direction": "bad", "sea_level_height_msl": -0.2},
    }
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert float(hass.states.get(height).state) == 0.0
    assert hass.states.get(direction).state == STATE_UNKNOWN
    assert float(hass.states.get(level).state) == pytest.approx(-0.2)

    response.json.return_value = deepcopy(marine_payload)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert float(hass.states.get(height).state) == pytest.approx(1.4)
    assert hass.states.get(direction).state == "E"
    assert entry.runtime_data is coordinator
    assert http[0].get.call_count == 4
