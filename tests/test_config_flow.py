"""Exercise the actual HA configuration and reconfiguration flows."""

from json import JSONDecodeError
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.ha_coastal_conditions.config_flow import (
    CoastalConditionsConfigFlow,
    _format_preview_value,
)
from custom_components.ha_coastal_conditions.const import (
    API_TIMEOUT, API_URL, CONF_ENABLED_SENSORS, CURRENT_VARIABLES, DOMAIN,
)
from custom_components.ha_coastal_conditions.sensor import SENSOR_DESCRIPTIONS
from tests.conftest import LAT, LON, NAME, UNIQUE_ID

USER_INPUT = {"name": NAME, "latitude": LAT, "longitude": LON}
MAP_INPUT = {"name": NAME, "location": {"latitude": LAT, "longitude": LON}}
ALL_KEYS = [d.key for d in SENSOR_DESCRIPTIONS]


@pytest.fixture
def setup_mock():
    """Isolate config-flow tests from platform setup (tested separately)."""
    with patch("custom_components.ha_coastal_conditions.async_setup_entry",
               new_callable=AsyncMock, return_value=True) as mock:
        yield mock


async def start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER},
    )


async def submit(hass, result, data):
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


def defaults(schema):
    return schema({})


@pytest.mark.parametrize("selection", [ALL_KEYS, ["wave_height", "wave_direction_name"], []])
async def test_user_flow(hass, http, setup_mock, selection):
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert defaults(result["data_schema"]) == {
        "name": "Coastal Conditions",
        "location": {"latitude": hass.config.latitude, "longitude": hass.config.longitude},
    }
    result = await submit(hass, result, MAP_INPUT)
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"name": NAME}
    assert defaults(result["data_schema"]) == {CONF_ENABLED_SENSORS: ALL_KEYS}
    session, _response = http
    session.get.assert_called_once()
    assert session.get.call_args.args == (API_URL,)
    assert session.get.call_args.kwargs["params"] == {
        "latitude": LAT, "longitude": LON,
        "current": ",".join(CURRENT_VARIABLES),
        "timezone": "auto", "models": "best_match",
    }
    assert session.get.call_args.kwargs["timeout"].total == API_TIMEOUT
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: selection})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {**USER_INPUT, CONF_ENABLED_SENSORS: selection}
    assert result["result"].unique_id == UNIQUE_ID
    assert result["result"].minor_version == 3
    await hass.async_block_till_done()


@pytest.mark.parametrize("key,value", [
    ("latitude", -90.01), ("latitude", 90.01),
    ("longitude", -180.01), ("longitude", 180.01),
    ("latitude", "invalid"), ("longitude", "invalid"),
    ("latitude", float("nan")), ("longitude", float("nan")),
    ("latitude", float("inf")), ("longitude", float("-inf")),
    ("latitude", None), ("longitude", []),
])
async def test_coordinate_validation(hass, http, key, value):
    # Test the integration's version-independent defence directly: newer HA
    # rejects these values before dispatch, while minimum HA can dispatch them.
    flow = CoastalConditionsConfigFlow()
    flow.hass = hass
    result = await flow.async_step_user({**MAP_INPUT, "location": {**MAP_INPUT["location"], key: value}})
    assert result["errors"] == {"location": "invalid_location"}
    http[0].get.assert_not_called()


@pytest.mark.parametrize("lat,lon", [(-90, -180), (90, 180), (0, 0), ("-26.65", "153.15")])
async def test_coordinate_boundaries(hass, http, lat, lon):
    form = await start(hass)
    value = form["data_schema"]({**MAP_INPUT, "location": {"latitude": lat, "longitude": lon}})
    assert value["location"]["latitude"] == float(lat)
    assert value["location"]["longitude"] == float(lon)
    result = await submit(hass, form, value)
    assert result["step_id"] == "confirm"
    assert http[0].get.call_args.kwargs["params"]["latitude"] == float(lat)
    assert http[0].get.call_args.kwargs["params"]["longitude"] == float(lon)


@pytest.mark.parametrize("location", [None, [], "invalid", {}, {"latitude": LAT}, {"longitude": LON}])
async def test_malformed_map_position_never_contacts_provider(hass, http, location):
    form = await start(hass)
    with pytest.raises(InvalidData):
        await submit(hass, form, {"name": NAME, "location": location})
    http[0].get.assert_not_called()
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_map_defaults_to_home_when_no_position_is_submitted(hass, http):
    result = await start(hass)
    result = await submit(hass, result, {"name": NAME})
    assert result["step_id"] == "confirm"
    assert http[0].get.call_args.kwargs["params"]["latitude"] == hass.config.latitude
    assert http[0].get.call_args.kwargs["params"]["longitude"] == hass.config.longitude


@pytest.mark.parametrize("data", [{"name": NAME}, {"name": NAME, "location": None}])
async def test_direct_step_rejects_missing_or_malformed_position(hass, http, data):
    flow = CoastalConditionsConfigFlow()
    flow.hass = hass
    result = await flow.async_step_user(data)
    assert result["errors"] == {"location": "invalid_location"}
    http[0].get.assert_not_called()


async def test_native_map_selector_schema(hass):
    from homeassistant.helpers.selector import LocationSelector
    from homeassistant.helpers import config_validation as cv

    result = await start(hass)
    assert [str(key) for key in result["data_schema"].schema] == ["name", "location"]
    selector = next(value for key, value in result["data_schema"].schema.items() if key == "location")
    assert isinstance(selector, LocationSelector)
    assert cv.custom_serializer(selector) == {"selector": {"location": {"radius": False, "icon": "mdi:surfing"}}}


async def test_map_created_location_loads_real_entities_with_flat_stored_coordinates(hass, http):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import entity_registry as er

    result = await start(hass)
    result = await submit(hass, result, MAP_INPUT)
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: ["wave_height"]})
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert dict(entry.data) == {**USER_INPUT, CONF_ENABLED_SENSORS: ["wave_height"]}
    assert "location" not in entry.data
    registry = er.async_get(hass)
    height_id = registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_height")
    assert height_id is not None
    assert hass.states.get(height_id).state == "1.4"
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_period") is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_reposition_after_failed_coverage_check_uses_new_coordinates(hass, http, setup_mock):
    response = http[1]
    response.json.side_effect = None
    response.json.return_value = {"error": True, "reason": "No marine cells"}
    result = await start(hass)
    result = await submit(hass, result, MAP_INPUT)
    assert result["errors"] == {"base": "no_marine_data"}
    assert defaults(result["data_schema"]) == MAP_INPUT
    response.json.return_value = {"current": {"wave_height": 1.2}}
    moved = {"name": "Another coast", "location": {"latitude": 0.0, "longitude": 0.0}}
    result = await submit(hass, result, moved)
    assert result["description_placeholders"] == {"name": "Another coast"}
    assert http[0].get.call_args.kwargs["params"]["latitude"] == 0.0
    assert http[0].get.call_args.kwargs["params"]["longitude"] == 0.0
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: ["wave_height"]})
    assert result["data"] == {"name": "Another coast", "latitude": 0.0, "longitude": 0.0,
                              CONF_ENABLED_SENSORS: ["wave_height"]}
    assert result["result"].unique_id == "0.0000_0.0000"
    await hass.async_block_till_done()


async def test_duplicate_rounded_coordinates(hass, http, entry):
    form = await start(hass)
    result = await submit(hass, form, {
        **MAP_INPUT, "location": {"latitude": LAT + 0.00001, "longitude": LON - 0.00001},
    })
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    http[0].get.assert_not_called()


def fail_response(http, kind):
    session, response = http
    if kind == "rate_limit":
        response.status = 429
    elif kind == "timeout":
        session.get.return_value.__aenter__.side_effect = TimeoutError("timeout")
    elif kind == "client":
        response.raise_for_status.side_effect = aiohttp.ClientError("server error")
    elif kind == "json_decode":
        response.json.side_effect = JSONDecodeError("Invalid JSON", "<html>", 0)
    elif kind == "unicode_decode":
        response.json.side_effect = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
    elif kind == "json_content_type":
        response.json.side_effect = aiohttp.ClientError("bad content type")
    else:
        response.json.side_effect = None
        response.json.return_value = {
            "error_body": {"error": True, "reason": "No marine cells"},
            "missing_current": {"timezone": "Australia/Brisbane"},
            "null_current": {"current": None},
            "list_current": {"current": []},
            "empty_current": {"current": {}},
            "all_null": {"current": {"time": "2026-12-21T00:00", "wave_height": None}},
            "invalid_current": {"current": {"wave_height": "1.4", "wave_direction": True}},
            "metadata_only": {"current": {"interval": 900, "other": 1}},
            "top_level_list": [],
            "top_level_null": None,
            "top_level_string": "invalid",
        }[kind]


ERRORS = [
    ("rate_limit", "cannot_connect"), ("timeout", "cannot_connect"),
    ("client", "cannot_connect"), ("error_body", "no_marine_data"),
    ("missing_current", "no_marine_data"), ("null_current", "no_marine_data"),
    ("list_current", "no_marine_data"), ("empty_current", "no_marine_data"),
    ("all_null", "no_marine_data"), ("invalid_current", "no_marine_data"),
    ("metadata_only", "no_marine_data"),
    ("json_decode", "cannot_connect"), ("unicode_decode", "cannot_connect"),
    ("json_content_type", "cannot_connect"),
    ("top_level_list", "cannot_connect"), ("top_level_null", "cannot_connect"),
    ("top_level_string", "cannot_connect"),
]


@pytest.mark.parametrize("kind,error", ERRORS)
async def test_error_then_recover(hass, http, marine_payload, setup_mock, kind, error):
    fail_response(http, kind)
    result = await start(hass)
    result = await submit(hass, result, MAP_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert defaults(result["data_schema"]) == MAP_INPUT
    session, response = http
    session.get.return_value.__aenter__.side_effect = None
    response.status = 200
    response.raise_for_status.side_effect = None
    response.json.side_effect = None
    response.json.return_value = marine_payload
    result = await submit(hass, result, MAP_INPUT)
    assert result["step_id"] == "confirm"
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: ["wave_height"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == UNIQUE_ID
    await hass.async_block_till_done()


@pytest.mark.parametrize("existing", [None, [], ["wave_height"]])
async def test_reconfigure_preserves_identity(hass, http, entry_factory, setup_mock, existing):
    data = dict(USER_INPUT)
    if existing is not None:
        data[CONF_ENABLED_SENSORS] = existing
    entry = entry_factory(data=data, options={"min_period": 12.0})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE,
                         "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert defaults(result["data_schema"]) == {
        CONF_ENABLED_SENSORS: ALL_KEYS if existing is None else existing,
    }
    selected = ["wave_period", "sea_surface_temperature"]
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: selected})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert dict(entry.data) == {**USER_INPUT, CONF_ENABLED_SENSORS: selected}
    assert entry.unique_id == UNIQUE_ID
    assert dict(entry.options) == {"min_period": 12.0}
    await hass.async_block_till_done()


@pytest.mark.parametrize("kind,error", ERRORS)
async def test_reconfigure_failure(hass, entry, http, kind, error):
    fail_response(http, kind)
    before = dict(entry.data)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE,
                         "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == error
    assert dict(entry.data) == before


@pytest.mark.parametrize("value,unit,expected", [
    (None, "m", "unknown"), (None, None, "unknown"),
    (0, "m", "0 m"), (1.4, "m", "1.4 m"),
    ("NE", None, "NE"), (90, "°", "90 °"),
])
def test_preview_format(value, unit, expected):
    assert _format_preview_value(value, unit) == expected


@pytest.mark.parametrize("key,label", [
    ("wave_height", "Wave height"),
    ("wave_direction_name", "Wave direction (compass)"),
])
def test_sensor_labels(key, label):
    assert CoastalConditionsConfigFlow()._sensor_label(key) == label


async def test_live_reconfigure(hass, http, entry_factory):
    """Reconfigure a loaded location and verify actual platform effects."""
    from homeassistant.const import STATE_UNAVAILABLE
    from homeassistant.helpers import entity_registry as er

    entry = entry_factory(
        data={**USER_INPUT, CONF_ENABLED_SENSORS: ["wave_height", "wave_period"]},
        options={"min_period": 10.0},
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    height_id = registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_height")
    period_id = registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_period")
    assert height_id is not None and period_id is not None
    assert hass.states.get(height_id).state != STATE_UNAVAILABLE
    assert hass.states.get(period_id).state != STATE_UNAVAILABLE

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE,
                         "entry_id": entry.entry_id},
    )
    result = await submit(hass, result, {
        CONF_ENABLED_SENSORS: ["wave_height", "sea_surface_temperature"],
    })
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.unique_id == UNIQUE_ID
    assert entry.options["min_period"] == 10.0
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_wave_height") == height_id
    assert hass.states.get(height_id).state != STATE_UNAVAILABLE
    # HA can retain the historical registry entry for a removed entity, but
    # the deselected entity must not be a live marine measurement.
    old_state = hass.states.get(period_id)
    assert old_state is None or old_state.state == STATE_UNAVAILABLE
    new_id = registry.async_get_entity_id("sensor", DOMAIN, f"{UNIQUE_ID}_sea_surface_temperature")
    assert new_id is not None
    assert hass.states.get(new_id).state != STATE_UNAVAILABLE
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

async def test_partial_readings_allow_setup_with_invalid_compass_source(hass, http, setup_mock):
    response = http[1]
    response.json.side_effect = None
    response.json.return_value = {
        "current": {
            "wave_height": 0.0,
            "sea_level_height_msl": -0.2,
            "wave_direction": "bad",
            "wind_wave_height": float("nan"),
        },
    }
    result = await start(hass)
    result = await submit(hass, result, MAP_INPUT)
    assert result["step_id"] == "confirm"
    result = await submit(hass, result, {CONF_ENABLED_SENSORS: ALL_KEYS})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == UNIQUE_ID
    await hass.async_block_till_done()
