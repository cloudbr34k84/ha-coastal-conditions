"""Marine HTTP contract and resilience tests."""

from copy import deepcopy
from datetime import timedelta

import aiohttp
import pytest

from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util

from custom_components.ha_coastal_conditions.const import (
    API_TIMEOUT, API_URL, CURRENT_VARIABLES, DAILY_VARIABLES,
    DEFAULT_SCAN_INTERVAL, HOURLY_VARIABLES,
)
from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from tests.conftest import LAT, LON, READINGS
from tests.ha_compat import async_fire_time_changed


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
    else:
        response.json.side_effect = None
        response.json.return_value = {
            "error_body": {"error": True, "reason": "No marine cells"},
            "error_no_reason": {"error": True},
            "missing_current": {},
            "null_current": {"current": None},
            "list_current": {"current": []},
        }[kind]
    coordinator = CoastalConditionsCoordinator(hass, entry)
    with pytest.raises(UpdateFailed, match=message):
        await coordinator._async_update_data()


@pytest.mark.parametrize("block", [None, [], {}, {"time": None}, {"time": "date"}, {"time": []}])
def test_empty_series(block):
    assert CoastalConditionsCoordinator._parse_series(block, ["wave_height"], "date") == []


@pytest.mark.parametrize("time_key", ["date", "datetime"])
def test_ragged_series(time_key):
    block = {
        "time": ["2026-12-31T23:00", "2027-01-01T00:00", "2027-01-01T01:00"],
        "wave_height": [0.0, None],
        "wave_period": [12, 13, 14, 15],
        "invalid_array": "invalid",
    }
    assert CoastalConditionsCoordinator._parse_series(
        block, ["wave_height", "wave_period", "invalid_array", "missing"], time_key
    ) == [
        {time_key: "2026-12-31T23:00", "wave_height": 0.0, "wave_period": 12},
        {time_key: "2027-01-01T00:00", "wave_height": None, "wave_period": 13},
        {time_key: "2027-01-01T01:00", "wave_period": 14},
    ]


async def test_partial_payload(hass, entry, http):
    response = http[1]
    response.json.side_effect = None
    response.json.return_value = {"current": {"wave_height": None, "wave_period": 0}}
    coordinator = CoastalConditionsCoordinator(hass, entry)
    assert await coordinator._async_update_data() == {
        "wave_height": None, "wave_period": 0, "timezone": None,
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
