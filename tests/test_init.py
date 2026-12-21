"""Setup, unloading, multiple locations, and config-entry migrations."""

from unittest.mock import AsyncMock, patch

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_coastal_conditions import async_migrate_entry, async_unload_entry
from custom_components.ha_coastal_conditions.const import CONF_ENABLED_SENSORS, DOMAIN
from custom_components.ha_coastal_conditions.sensor import (
    PREVIOUS_DEFAULT_SENSOR_KEYS, REMOVED_SENSOR_KEYS, SENSOR_DESCRIPTIONS,
)
from tests.conftest import LAT, LON, NAME, UNIQUE_ID

ALL_KEYS = {d.key for d in SENSOR_DESCRIPTIONS}
BASE_DATA = {"name": NAME, "latitude": LAT, "longitude": LON}


async def test_load_unload_reload(hass, loaded_entry, http):
    entry = loaded_entry
    assert entry.state is ConfigEntryState.LOADED
    assert http[0].get.call_count == 1
    registry = er.async_get(hass)
    before = {item.unique_id: item.entity_id
              for item in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert len(before) == 29
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert http[0].get.call_count == 2
    assert {item.unique_id: item.entity_id
            for item in er.async_entries_for_config_entry(registry, entry.entry_id)} == before


async def test_failed_setup(hass, entry, http):
    http[1].status = 429
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)


async def test_unload_failure(hass, entry):
    with patch.object(hass.config_entries, "async_unload_platforms",
                      new_callable=AsyncMock, return_value=False) as mock:
        assert not await async_unload_entry(hass, entry)
        mock.assert_awaited_once_with(entry, [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER])


async def test_two_locations(hass, entry_factory, http):
    first = entry_factory(data={**BASE_DATA, CONF_ENABLED_SENSORS: ["wave_height"]})
    second = entry_factory(data={**BASE_DATA, "name": "Second Coast",
                                 "latitude": -27.0, "longitude": 153.5,
                                 CONF_ENABLED_SENSORS: ["wave_period"]},
                           unique_id="-27.0000_153.5000", title="Second Coast")
    # The first setup can cause HA to load all pending entries for the
    # integration automatically; don't attempt to set up a loaded entry again.
    for entry in (first, second):
        if entry.state is ConfigEntryState.NOT_LOADED:
            assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
    assert http[0].get.call_count == 2
    assert first.runtime_data is not second.runtime_data
    assert sorted(call.kwargs["params"]["latitude"] for call in http[0].get.call_args_list) == sorted([LAT, -27.0])
    registry = er.async_get(hass)
    assert len(er.async_entries_for_config_entry(registry, first.entry_id)) == 7
    assert len(er.async_entries_for_config_entry(registry, second.entry_id)) == 7
    for entry in (first, second):
        assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize("stored", [None, sorted(PREVIOUS_DEFAULT_SENSOR_KEYS),
                                   ["wave_height"], []])
async def test_migrate_minor_1(hass, entry_factory, stored):
    data = dict(BASE_DATA)
    if stored is not None:
        data[CONF_ENABLED_SENSORS] = stored
    entry = entry_factory(data=data, minor_version=1, options={"min_period": 12})
    assert await async_migrate_entry(hass, entry)
    assert entry.minor_version == 3
    expected = ALL_KEYS if stored is None or set(stored) == PREVIOUS_DEFAULT_SENSOR_KEYS else set(stored)
    assert set(entry.data[CONF_ENABLED_SENSORS]) == expected
    assert entry.unique_id == UNIQUE_ID
    assert dict(entry.options) == {"min_period": 12}
    assert entry.data["name"] == NAME


@pytest.mark.parametrize("stored", [None, ["wave_height"], ["wave_height", *sorted(REMOVED_SENSOR_KEYS)]])
async def test_migrate_minor_2(hass, entry_factory, stored):
    data = dict(BASE_DATA)
    if stored is not None:
        data[CONF_ENABLED_SENSORS] = stored
    entry = entry_factory(data=data, minor_version=2)
    registry = er.async_get(hass)
    # Some, not all, of the retired entities exist in the registry.
    retired = sorted(REMOVED_SENSOR_KEYS)[:2]
    for key in [*retired, "wave_height"]:
        registry.async_get_or_create("sensor", DOMAIN, f"{UNIQUE_ID}_{key}", config_entry=entry)
    assert await async_migrate_entry(hass, entry)
    assert entry.minor_version == 3
    for key in REMOVED_SENSOR_KEYS:
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_{key}") is None
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_height")
    if stored is None:
        assert CONF_ENABLED_SENSORS not in entry.data
    else:
        assert entry.data[CONF_ENABLED_SENSORS] == ["wave_height"]


async def test_current_schema_no_change(hass, entry):
    old = dict(entry.data)
    assert await async_migrate_entry(hass, entry)
    assert dict(entry.data) == old
    assert entry.minor_version == 3


async def test_reject_future_major_version(hass, entry_factory):
    entry = entry_factory(version=2)
    with pytest.raises(ConfigEntryError) as err:
        await async_migrate_entry(hass, entry)
    assert err.value.translation_key == "migration_newer_version"
    assert entry.version == 2
