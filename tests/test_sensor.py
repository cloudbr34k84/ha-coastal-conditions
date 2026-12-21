"""Each sensor, forecast mapping, compass calculation and surf rating."""

from copy import deepcopy

import pytest

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er

from custom_components.ha_coastal_conditions.const import CONF_ENABLED_SENSORS, DOMAIN
from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from custom_components.ha_coastal_conditions.sensor import (
    CoastalConditionsSensor, SENSOR_DESCRIPTIONS, SurfRatingSensor, degrees_to_compass,
)
from tests.conftest import LAT, LON, NAME, READINGS, UNIQUE_ID
from tests.ha_compat import device_info_value

COMPASS_READINGS = {
    "wave_direction_name": "E",
    "swell_wave_direction_name": "NE",
    "secondary_swell_wave_direction_name": "W",
    "ocean_current_direction_name": "NW",
}
DAILY_KEYS = {
    "wave_height": "wave_height_max",
    "wave_direction": "wave_direction_dominant",
    "wave_period": "wave_period_max",
    "swell_wave_height": "swell_wave_height_max",
    "swell_wave_direction": "swell_wave_direction_dominant",
    "swell_wave_period": "swell_wave_period_max",
    "swell_wave_peak_period": "swell_wave_peak_period_max",
    "wind_wave_height": "wind_wave_height_max",
    "wind_wave_direction": "wind_wave_direction_dominant",
    "wind_wave_period": "wind_wave_period_max",
    "wind_wave_peak_period": "wind_wave_peak_period_max",
}
EXPECTED_UNITS = {
    "wave_height": "m", "wave_direction": "°", "wave_period": "s",
    "wind_wave_height": "m", "wind_wave_direction": "°", "wind_wave_period": "s",
    "wind_wave_peak_period": "s", "swell_wave_height": "m",
    "swell_wave_direction": "°", "swell_wave_period": "s", "swell_wave_peak_period": "s",
    "secondary_swell_wave_height": "m", "secondary_swell_wave_direction": "°",
    "secondary_swell_wave_period": "s", "sea_level_height_msl": "m",
    "sea_surface_temperature": "°C", "ocean_current_velocity": "km/h",
    "ocean_current_direction": "°", "invert_barometer_height": "m",
}
DESCRIPTIONS = {description.key: description for description in SENSOR_DESCRIPTIONS}


@pytest.mark.parametrize("degrees,expected", [
    (None, None), (0, "N"), (22.5, "NNE"), (45, "NE"), (67.5, "ENE"),
    (90, "E"), (112.5, "ESE"), (135, "SE"), (157.5, "SSE"), (180, "S"),
    (202.5, "SSW"), (225, "SW"), (247.5, "WSW"), (270, "W"),
    (292.5, "WNW"), (315, "NW"), (337.5, "NNW"),
    (359.9, "N"), (360, "N"), (-22.5, "NNW"),
    (11.24, "N"), (11.26, "NNE"), (348.74, "NNW"), (348.76, "N"),
])
def test_compass(degrees, expected):
    assert degrees_to_compass(degrees) == expected


def test_sensor_inventory():
    assert set(DESCRIPTIONS) == set(READINGS) | set(COMPASS_READINGS)
    assert len(SENSOR_DESCRIPTIONS) == 23
    assert {key: d.native_unit_of_measurement for key, d in DESCRIPTIONS.items()} == {
        **EXPECTED_UNITS, **dict.fromkeys(COMPASS_READINGS, None),
    }
    assert {key: d.daily_key for key, d in DESCRIPTIONS.items() if d.daily_key} == DAILY_KEYS


@pytest.mark.parametrize("key", sorted(set(READINGS) | set(COMPASS_READINGS)))
async def test_every_sensor(hass, entry, http, marine_payload, key):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    coordinator.data = await coordinator._async_update_data()
    sensor = CoastalConditionsSensor(coordinator, entry, DESCRIPTIONS[key])
    assert sensor.unique_id == f"{UNIQUE_ID}_{key}"
    assert sensor.native_value == {**READINGS, **COMPASS_READINGS}[key]
    assert device_info_value(sensor.device_info, "identifiers") == {(DOMAIN, UNIQUE_ID)}
    attrs = sensor.extra_state_attributes
    if key in COMPASS_READINGS:
        assert attrs is None
    else:
        expected = {"hourly_forecast": [
            {"datetime": timestamp, key: value}
            for timestamp, value in zip(marine_payload["hourly"]["time"],
                                        marine_payload["hourly"][key], strict=True)
        ]}
        if key in DAILY_KEYS:
            expected["forecast"] = [
                {"date": timestamp, key: value}
                for timestamp, value in zip(marine_payload["daily"]["time"],
                                            marine_payload["daily"][DAILY_KEYS[key]], strict=True)
            ]
        assert attrs == expected
    # Provider can return null for individual variables (including compass source).
    coordinator.data = {"timezone": "Australia/Brisbane",
                        **dict.fromkeys(READINGS, None)}
    assert sensor.native_value is None
    if key in COMPASS_READINGS:
        assert sensor.extra_state_attributes is None
    else:
        assert sensor.extra_state_attributes["hourly_forecast"] == []


async def test_sensor_without_data(hass, entry, http):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    sensor = CoastalConditionsSensor(coordinator, entry, DESCRIPTIONS["wave_height"])
    assert sensor.native_value is None
    assert sensor.extra_state_attributes is None


async def test_missing_forecast_values(hass, entry, http):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    coordinator.data = {
        "wave_height": 0,
        "daily_forecast": [{"date": "2026-12-21"}, {"date": "2026-12-22", "wave_height_max": None}],
        "hourly_forecast": [{"datetime": "2026-12-21T00:00"}, {"datetime": "2026-12-21T01:00", "wave_height": 0}],
    }
    sensor = CoastalConditionsSensor(coordinator, entry, DESCRIPTIONS["wave_height"])
    assert sensor.native_value == 0
    assert sensor.extra_state_attributes == {
        "forecast": [{"date": "2026-12-21", "wave_height": None},
                     {"date": "2026-12-22", "wave_height": None}],
        "hourly_forecast": [{"datetime": "2026-12-21T00:00", "wave_height": None},
                            {"datetime": "2026-12-21T01:00", "wave_height": 0}],
    }


def entity_id(hass, platform, key, unique_id=UNIQUE_ID):
    value = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{unique_id}_{key}")
    assert value is not None
    return value


async def test_refresh_updates_state_and_availability(hass, loaded_entry, http, marine_payload):
    height_id = entity_id(hass, "sensor", "wave_height")
    assert float(hass.states.get(height_id).state) == pytest.approx(1.4)
    changed = deepcopy(marine_payload)
    changed["current"]["wave_height"] = None
    http[1].json.side_effect = None
    http[1].json.return_value = changed
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(height_id).state == STATE_UNKNOWN
    http[1].status = 429
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(height_id).state == STATE_UNAVAILABLE
    http[1].status = 200
    changed["current"]["wave_height"] = 1.8
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(height_id).state) == pytest.approx(1.8)


@pytest.mark.parametrize("selection", [[], ["wave_height", "wave_period"], ["invalid_key"]])
async def test_sensor_selection(hass, entry_factory, http, selection):
    entry = entry_factory(data={
        "name": NAME, "latitude": LAT, "longitude": LON,
        CONF_ENABLED_SENSORS: selection,
    })
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    sensors = {item.unique_id for item in er.async_entries_for_config_entry(registry, entry.entry_id)
               if item.domain == "sensor"}
    assert sensors == {f"{UNIQUE_ID}_{key}" for key in selection if key in DESCRIPTIONS} | {
        f"{UNIQUE_ID}_surf_rating"
    }
    assert entity_id(hass, "binary_sensor", "good_surf")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_surf_rating(hass, loaded_entry):
    state = hass.states.get(entity_id(hass, "sensor", "surf_rating"))
    assert state.state == "epic"
    assert 95 < state.attributes["score"] <= 100
    window = state.attributes["next_good_window"]
    assert len(window) == 3
    assert [item["datetime"] for item in window] == [
        "2026-12-21T00:00", "2026-12-21T01:00", "2026-12-21T02:00",
    ]


async def test_surf_rating_empty_and_no_forecast(hass, entry, http):
    coordinator = CoastalConditionsCoordinator(hass, entry)
    sensor = SurfRatingSensor(coordinator, entry)
    assert sensor.native_value is None
    assert sensor.extra_state_attributes is None
    coordinator.data = dict(READINGS)
    assert sensor.native_value == "epic"
    assert sensor.extra_state_attributes["next_good_window"] == []
