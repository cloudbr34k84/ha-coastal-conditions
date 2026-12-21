"""Device identity and registry grouping."""

from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.ha_coastal_conditions.const import DOMAIN
from custom_components.ha_coastal_conditions.entity import build_device_info
from tests.conftest import LAT, LON, NAME, UNIQUE_ID
from tests.ha_compat import device_info_value


def test_device_info(entry):
    info = build_device_info(entry)
    assert device_info_value(info, "identifiers") == {(DOMAIN, UNIQUE_ID)}
    assert device_info_value(info, "name") == NAME
    assert device_info_value(info, "manufacturer") == "Open-Meteo"
    assert device_info_value(info, "model") == "Coastal Conditions"
    assert device_info_value(info, "configuration_url") == "https://open-meteo.com/en/docs/marine-weather-api"


def test_device_name_fallback(entry_factory):
    entry = entry_factory(data={"latitude": LAT, "longitude": LON}, title="Fallback")
    assert device_info_value(build_device_info(entry), "name") == "Fallback"


async def test_device_groups_all_entities(hass, loaded_entry):
    registry = dr.async_get(hass)
    entries = er.async_entries_for_config_entry(er.async_get(hass), loaded_entry.entry_id)
    assert len(entries) == 29
    device_ids = {item.device_id for item in entries}
    assert len(device_ids) == 1
    device_id = device_ids.pop()
    assert device_id is not None
    device = registry.async_get(device_id)
    assert device is not None
    assert device.identifiers == {(DOMAIN, UNIQUE_ID)}
    assert device.name == NAME
    assert device.manufacturer == "Open-Meteo"
