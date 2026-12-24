"""Stable manifest, API and translation contracts."""

import json
from pathlib import Path

from custom_components.ha_coastal_conditions.const import (
    API_TIMEOUT, API_URL, CURRENT_VARIABLES, DAILY_VARIABLES,
    DOMAIN, FORECAST_DAYS, FORECAST_HOURS, HOURLY_VARIABLES,
)
from custom_components.ha_coastal_conditions.number import THRESHOLD_DESCRIPTIONS
from custom_components.ha_coastal_conditions.sensor import REMOVED_SENSOR_KEYS, SENSOR_DESCRIPTIONS
from tests.conftest import READINGS

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / DOMAIN


def test_api_contract():
    assert API_URL == "https://marine-api.open-meteo.com/v1/marine"
    assert API_TIMEOUT == 10
    assert len(CURRENT_VARIABLES) == len(set(CURRENT_VARIABLES)) == 19
    assert set(CURRENT_VARIABLES) == set(READINGS)
    assert HOURLY_VARIABLES == CURRENT_VARIABLES
    assert len(DAILY_VARIABLES) == len(set(DAILY_VARIABLES)) == 11
    assert FORECAST_DAYS == 7
    assert FORECAST_HOURS == 24
    assert not REMOVED_SENSOR_KEYS.intersection(CURRENT_VARIABLES)


def test_manifest_and_translations():
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    hacs = json.loads((ROOT / "hacs.json").read_text())
    strings = json.loads((COMPONENT / "strings.json").read_text())
    assert manifest["domain"] == DOMAIN
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "cloud_polling"
    assert hacs["homeassistant"] == "2026.10.0"
    assert strings == json.loads((COMPONENT / "translations" / "en.json").read_text())
    assert set(strings["entity"]["sensor"]) == {
        *[description.translation_key for description in SENSOR_DESCRIPTIONS], "surf_rating",
    }
    assert set(strings["entity"]["binary_sensor"]) == {"good_surf"}
    assert set(strings["entity"]["number"]) == {d.translation_key for d in THRESHOLD_DESCRIPTIONS}
    assert set(strings["config"]["error"]) == {"cannot_connect", "no_marine_data", "invalid_location"}
    assert set(strings["config"]["step"]["user"]["data"]) == {"name", "location"}
