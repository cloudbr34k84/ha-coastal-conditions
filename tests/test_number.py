"""Threshold number entities and instantaneous recalculation."""

from unittest.mock import patch

import pytest

from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_coastal_conditions.number import THRESHOLD_DESCRIPTIONS, SurfThresholdNumber
from custom_components.ha_coastal_conditions.surf_score import DEFAULT_SURF_OPTIONS
from tests.test_sensor import entity_id

LIMITS = {
    "min_wave_height": (0, 10, 0.1, "m"),
    "max_wave_height": (0.1, 15, 0.1, "m"),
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

@pytest.mark.parametrize("key,value", [
    ("min_wave_height", 2.1),
    ("max_wave_height", 0.7),
])
async def test_reject_inverted_range_via_service(hass, loaded_entry, http, key, value):
    entry = loaded_entry
    number_id = entity_id(hass, "number", key)
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    before = dict(entry.options)
    previous_state = hass.states.get(number_id).state
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": number_id, "value": value}, blocking=True,
        )
    assert err.value.translation_key == "invalid_surf_threshold"
    assert dict(entry.options) == before
    assert hass.states.get(number_id).state == previous_state
    assert hass.states.get(good_id).state == "on"
    assert http[0].get.call_count == 1


@pytest.mark.parametrize("key,value", [
    ("max_wave_height", 0.0),
    ("min_period", 0.0),
    ("min_wave_height", -1.0),
    ("max_chop_ratio", float("nan")),
])
async def test_invalid_native_value_rejected_before_write(entry, key, value):
    description = next(d for d in THRESHOLD_DESCRIPTIONS if d.key == key)
    entity = SurfThresholdNumber(entry, description)
    before = dict(entry.options)
    with pytest.raises(ServiceValidationError) as err:
        await entity.async_set_native_value(value)
    assert err.value.translation_key == "invalid_surf_threshold"
    assert dict(entry.options) == before


async def test_repair_legacy_thresholds_without_reload(hass, entry_factory, http):
    legacy = {"max_wave_height": 0.0, "min_period": 0.0}
    entry = entry_factory(options=legacy)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    rating_id = entity_id(hass, "sensor", "surf_rating")
    assert dict(entry.options) == legacy
    assert hass.states.get(good_id).state == "off"
    assert hass.states.get(rating_id).state == "poor"
    assert hass.states.get(rating_id).attributes["score"] == 0.0
    assert hass.states.get(rating_id).attributes["next_good_window"] == []

    for key, value in (("max_wave_height", 2.0), ("min_period", 8.0)):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id(hass, "number", key),
                                    "value": value}, blocking=True,
        )
        await hass.async_block_till_done()
        assert entry.runtime_data is runtime
        assert entry.options[key] == value
        assert http[0].get.call_count == 1
        if key == "max_wave_height":
            assert hass.states.get(good_id).state == "off"
            assert entry.options["min_period"] == 0.0

    assert hass.states.get(good_id).state == "on"
    assert hass.states.get(rating_id).state == "epic"
    assert len(hass.states.get(rating_id).attributes["next_good_window"]) == 3
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert dict(entry.options) == {"max_wave_height": 2.0, "min_period": 8.0}
    assert hass.states.get(good_id).state == "on"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
