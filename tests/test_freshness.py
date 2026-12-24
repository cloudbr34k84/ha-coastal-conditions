"""Current timestamps must establish a recent instant before publishing values."""

from copy import deepcopy

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from tests.test_sensor import entity_id


@pytest.mark.parametrize("stamp,offset,valid", [
    ("2026-12-20T14:00Z", None, True),
    ("2026-12-21T00:00", 36000, True),
    ("2026-12-20T10:30-03:30", None, True),
    ("2026-12-20T12:00Z", None, True),
    ("2026-12-20T11:59:59Z", None, False),
    ("2026-12-20T14:15Z", None, True),
    ("2026-12-20T14:15:01Z", None, False),
    ("2026-12-19T14:00Z", 0, False),
    ("2026-12-21T14:00Z", 0, False),
    (None, 0, False), ("bad", 0, False), (False, 0, False),
    ("2026-12-20T14:00", None, False),
    ("2026-12-20T14:00", True, False),
])
async def test_current_timestamp_bounds(hass, entry, http, marine_payload, stamp, offset, valid):
    payload = deepcopy(marine_payload)
    payload["current"]["time"] = stamp
    payload["utc_offset_seconds"] = offset
    before = deepcopy(payload)
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    coordinator = CoastalConditionsCoordinator(hass, entry)
    if valid:
        assert (await coordinator._async_update_data())["wave_height"] == 1.4
    else:
        with pytest.raises(UpdateFailed, match="current timestamp"):
            await coordinator._async_update_data()
    assert payload == before


async def test_missing_current_timestamp_retries_setup(hass, entry, http, marine_payload):
    payload = deepcopy(marine_payload)
    del payload["current"]["time"]
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_stale_successful_http_makes_real_entities_unavailable_then_recovers(
    hass, loaded_entry, http, marine_payload, freezer,
):
    coordinator = loaded_entry.runtime_data
    before = deepcopy(coordinator.data)
    ids = [entity_id(hass, domain, key) for domain, key in [
        ("sensor", "wave_height"), ("sensor", "surf_rating"),
        ("binary_sensor", "good_surf"),
    ]]
    http[1].json.side_effect = None
    http[1].json.return_value = deepcopy(marine_payload)
    freezer.move_to("2026-12-20T16:01:00Z")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not coordinator.last_update_success
    assert coordinator.data == before
    assert [hass.states.get(e).state for e in ids] == ["unavailable"] * 3
    http[1].json.return_value["current"]["time"] = "2026-12-20T16:00Z"
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert [hass.states.get(e).state for e in ids] == ["1.4", "epic", "on"]
    assert loaded_entry.runtime_data is coordinator
