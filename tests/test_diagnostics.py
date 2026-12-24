"""Diagnostics redact entry coordinates and expose coordinator status."""

from datetime import timedelta
from copy import deepcopy
import json

from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from custom_components.ha_coastal_conditions.diagnostics import async_get_config_entry_diagnostics
from tests.conftest import UNIQUE_ID


async def test_diagnostics(hass, loaded_entry):
    entry = loaded_entry
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["entry"]["title"] == "**REDACTED**"
    assert result["entry"]["unique_id"] == "**REDACTED**"
    assert result["entry"]["data"]["latitude"] == "**REDACTED**"
    assert result["entry"]["data"]["longitude"] == "**REDACTED**"
    assert UNIQUE_ID not in str(result)
    assert result["coordinator"] == {
        "last_update_success": True, "last_exception": None,
        "update_interval_seconds": 1800.0,
    }
    assert result["current_data"]["wave_height"] == 1.4
    assert result["current_data"]["daily_forecast_rows"] == 7
    assert result["current_data"]["hourly_forecast_rows"] == 24


async def test_diagnostics_failed_update(hass, loaded_entry, http):
    http[1].status = 429
    await loaded_entry.runtime_data.async_refresh()
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert not result["coordinator"]["last_update_success"]
    assert result["coordinator"]["last_exception"] == "UpdateFailed"
    assert result["current_data"]["wave_height"] == 1.4


async def test_diagnostics_without_poll_interval(hass, entry, http):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    entry.runtime_data = coordinator
    assert coordinator.update_interval == timedelta(minutes=30)
    coordinator.update_interval = None
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["coordinator"]["update_interval_seconds"] is None
    assert result["current_data"] is None


async def test_private_strings_and_nested_provider_metadata_never_escape(hass, loaded_entry):
    coordinator = loaded_entry.runtime_data
    private = "PRIVATE-ADDRESS-AND-TOKEN"
    hass.config_entries.async_update_entry(
        loaded_entry, title=private,
        data={**loaded_entry.data, "name": private, "future_secret": {"token": private}},
    )
    coordinator.last_exception = UpdateFailed(
        f"GET https://example.invalid/?latitude=-26.65&longitude=153.15&token={private}"
    )
    coordinator.data.update({
        "provider_metadata": {"address": private}, "timezone": private,
        "time": private, "wave_height": private,
        "daily_forecast": [{"date": private, "wave_height_max": private}],
        "hourly_forecast": [{"datetime": private, "wave_height": private}],
    })
    before = deepcopy(coordinator.data)
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    text = json.dumps(result, allow_nan=False)
    assert private not in text
    assert "-26.65" not in text and "153.15" not in text
    assert result["current_data"]["wave_height"] is None
    assert result["current_data"]["daily_forecast_rows"] == 1
    assert result["coordinator"]["last_exception"] == "UpdateFailed"
    assert coordinator.data == before
    result["current_data"]["wave_period"] = 999
    assert coordinator.data["wave_period"] == before["wave_period"]
