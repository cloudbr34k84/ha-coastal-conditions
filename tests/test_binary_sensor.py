"""Good Surf binary sensor contract and availability."""

import pytest

from custom_components.ha_coastal_conditions.binary_sensor import GoodSurfBinarySensor
from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from tests.conftest import READINGS, UNIQUE_ID
from tests.test_sensor import entity_id


async def test_good_surf_state(hass, loaded_entry):
    state = hass.states.get(entity_id(hass, "binary_sensor", "good_surf"))
    rating = hass.states.get(entity_id(hass, "sensor", "surf_rating"))
    assert state.state == "on"
    assert state.attributes["rating"] == rating.state
    assert state.attributes["score"] == rating.attributes["score"]


@pytest.mark.parametrize("changes,expected", [
    ({}, True), ({"wave_height": 0.1}, False),
    ({"wave_height": 4.0}, False), ({"swell_wave_period": 4.0}, False),
    ({"wind_wave_height": 1.0}, False),
    ({"wave_height": None}, False),
])
async def test_thresholds(hass, entry, http, changes, expected):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    sensor = GoodSurfBinarySensor(coordinator, entry)
    assert sensor.unique_id == f"{UNIQUE_ID}_good_surf"
    assert sensor.is_on is None
    assert sensor.extra_state_attributes is None
    coordinator.data = {**READINGS, **changes}
    assert sensor.is_on is expected
    assert set(sensor.extra_state_attributes) == {"rating", "score"}
