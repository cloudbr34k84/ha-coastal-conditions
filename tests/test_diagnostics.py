"""Diagnostics redact entry coordinates and expose coordinator status."""

from datetime import timedelta

from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from custom_components.ha_coastal_conditions.diagnostics import async_get_config_entry_diagnostics
from tests.conftest import NAME, UNIQUE_ID


async def test_diagnostics(hass, loaded_entry):
    entry = loaded_entry
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["entry"]["title"] == NAME
    assert result["entry"]["unique_id"] == "**REDACTED**"
    assert result["entry"]["data"]["latitude"] == "**REDACTED**"
    assert result["entry"]["data"]["longitude"] == "**REDACTED**"
    assert UNIQUE_ID not in str(result)
    assert result["coordinator"] == {
        "last_update_success": True, "last_exception": None,
        "update_interval_seconds": 1800.0,
    }
    assert result["current_data"]["wave_height"] == 1.4
    assert len(result["current_data"]["daily_forecast"]) == 7


async def test_diagnostics_failed_update(hass, loaded_entry, http):
    http[1].status = 429
    await loaded_entry.runtime_data.async_refresh()
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert not result["coordinator"]["last_update_success"]
    assert "429" in result["coordinator"]["last_exception"]
    assert result["current_data"]["wave_height"] == 1.4


async def test_diagnostics_without_poll_interval(hass, entry, http):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    entry.runtime_data = coordinator
    assert coordinator.update_interval == timedelta(minutes=30)
    coordinator.update_interval = None
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["coordinator"]["update_interval_seconds"] is None
    assert result["current_data"] is None
