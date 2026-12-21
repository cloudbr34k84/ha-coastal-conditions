"""Threshold number entities and instantaneous recalculation."""

from unittest.mock import patch

import pytest

from custom_components.ha_coastal_conditions.number import THRESHOLD_DESCRIPTIONS, SurfThresholdNumber
from custom_components.ha_coastal_conditions.surf_score import DEFAULT_SURF_OPTIONS
from tests.test_sensor import entity_id

LIMITS = {
    "min_wave_height": (0, 10, 0.1, "m"),
    "max_wave_height": (0, 15, 0.1, "m"),
    "min_period": (1, 30, 0.5, "s"),
    "max_chop_ratio": (0.05, 1.0, 0.05, None),
}


@pytest.mark.parametrize("description", THRESHOLD_DESCRIPTIONS, ids=lambda d: d.key)
async def test_number_properties(entry, description):
    entity = SurfThresholdNumber(entry, description)
    assert entity.native_value == DEFAULT_SURF_OPTIONS[description.key]
    assert (entity.native_min_value, entity.native_max_value, entity.native_step,
            entity.native_unit_of_measurement) == LIMITS[description.key]


@pytest.mark.parametrize("key,value", [
    ("min_wave_height", 1.5), ("max_wave_height", 1.3),
    ("min_period", 15.0), ("max_chop_ratio", 0.05),
])
async def test_threshold_change(hass, loaded_entry, http, key, value):
    entry = loaded_entry
    number_id = entity_id(hass, "number", key)
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    assert hass.states.get(good_id).state == "on"
    runtime_before = entry.runtime_data
    with patch.object(hass.config_entries, "async_reload",
                      wraps=hass.config_entries.async_reload) as reload:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": number_id, "value": value}, blocking=True,
        )
        await hass.async_block_till_done()
        reload.assert_not_called()
    assert entry.runtime_data is runtime_before
    assert entry.options[key] == value
    assert float(hass.states.get(number_id).state) == pytest.approx(value)
    assert hass.states.get(good_id).state == "off"
    assert http[0].get.call_count == 1
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get(number_id).state) == pytest.approx(value)
