"""Shared fixtures: real HA core, synthetic marine data and offline HTTP."""

from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.ha_coastal_conditions.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    DAILY_VARIABLES,
    DOMAIN,
    HOURLY_VARIABLES,
)
from tests.ha_compat import MockConfigEntry

LAT = -26.65
LON = 153.15
UNIQUE_ID = "-26.6500_153.1500"
NAME = "Test Coast"

# Independent expected input values (not generated from sensor descriptions).
READINGS = {
    "wave_height": 1.4,
    "wave_direction": 90,
    "wave_period": 10,
    "wind_wave_height": 0.1,
    "wind_wave_direction": 180,
    "wind_wave_period": 4,
    "wind_wave_peak_period": 5,
    "swell_wave_height": 1.2,
    "swell_wave_direction": 45,
    "swell_wave_period": 14,
    "swell_wave_peak_period": 15,
    "secondary_swell_wave_height": 0.3,
    "secondary_swell_wave_direction": 270,
    "secondary_swell_wave_period": 7,
    "sea_level_height_msl": -0.2,
    "sea_surface_temperature": 24.5,
    "ocean_current_velocity": 2.5,
    "ocean_current_direction": 315,
    "invert_barometer_height": 0.05,
}


@pytest.fixture(autouse=True)
def fixed_forecast_clock(freezer):
    """Keep synthetic forecasts upcoming independently of the test run date."""
    freezer.move_to("2026-12-20T14:00:00+00:00")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow custom integrations in both supported harnesses."""
    yield


@pytest.fixture
def marine_payload():
    """Return a realistic 7-day/24-hour payload with distinct daily values."""
    daily = {
        "time": [f"2026-12-{day:02d}" for day in range(21, 28)],
        **{key: [idx + n / 10 for n in range(7)]
           for idx, key in enumerate(DAILY_VARIABLES, 1)},
    }
    hourly = {
        "time": [f"2026-12-21T{hour:02d}:00" for hour in range(24)],
        **{key: [READINGS[key]] * 24 for key in HOURLY_VARIABLES},
    }
    return {
        "latitude": LAT,
        "longitude": LON,
        "timezone": "Australia/Brisbane",
        "utc_offset_seconds": 36000,
        "current": {"time": datetime.now(UTC).isoformat(timespec="minutes"), **deepcopy(READINGS)},
        "daily": daily,
        "hourly": hourly,
    }


@pytest.fixture
def http(marine_payload):
    """Mock only the network boundary, not the coordinator or integration."""
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(side_effect=lambda: deepcopy(marine_payload))
    session = MagicMock()
    session.get.return_value.__aenter__.return_value = response
    with (
        patch("custom_components.ha_coastal_conditions.coordinator.async_get_clientsession",
              return_value=session),
        patch("custom_components.ha_coastal_conditions.config_flow.async_get_clientsession",
              return_value=session),
    ):
        yield session, response


@pytest.fixture
def entry_factory(hass):
    """Create isolated entries without installing any real integration."""
    def factory(*, data=None, options=None, version=1, minor_version=3,
                unique_id=UNIQUE_ID, title=NAME):
        entry = MockConfigEntry(
            domain=DOMAIN,
            title=title,
            unique_id=unique_id,
            data=data if data is not None else {
                "name": NAME, CONF_LATITUDE: LAT, CONF_LONGITUDE: LON,
            },
            options=options or {},
            version=version,
            minor_version=minor_version,
        )
        entry.add_to_hass(hass)
        return entry
    return factory


@pytest.fixture
def entry(entry_factory):
    return entry_factory()


@pytest.fixture
async def loaded_entry(hass, entry, http):
    """Load through HA's public config-entry interface."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    if entry.state.name == "LOADED":
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
