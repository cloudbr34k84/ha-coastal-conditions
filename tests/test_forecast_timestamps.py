"""Independent timestamp, row alignment, UTC ordering and real entity checks."""

from copy import deepcopy
from datetime import UTC, datetime

import pytest

from custom_components.ha_coastal_conditions.coordinator import CoastalConditionsCoordinator
from custom_components.ha_coastal_conditions.forecast import (
    ordered_forecast, parse_forecast_timestamp,
)
from custom_components.ha_coastal_conditions.surf_score import (
    DEFAULT_SURF_OPTIONS, best_upcoming_window,
)
from tests.test_sensor import entity_id

GOOD = {
    "wave_height": 1.4, "wave_period": 14,
    "swell_wave_height": 1.2, "wind_wave_height": 0,
}


@pytest.mark.parametrize("value", [
    None, True, 0, [], {}, "", "bad", "2026-12-24", "20261224T1200",
    "2026-12-24 12:00", "2026-W52-4T12:00", "2026-12-24T12:00z",
    "2026-02-29T12:00", "2026-13-24T12:00", "2026-12-32T12:00",
    "2026-12-24T24:00", "2026-12-24T12:60", "2026-12-24T12:00:60",
    "2026-12-24T12:00+24:00", "2026-12-24T12:00+01:60",
    "2026-12-24T12:00-00:90", "0001-01-01T00:00+01:00",
    "9999-12-31T23:59-01:00", "2026-12-24T12:00:00.1234567Z",
])
def test_invalid_hourly_time(value):
    assert parse_forecast_timestamp(value, "datetime") is None


@pytest.mark.parametrize("value", [
    None, False, 20261224, [], {}, "", "2026-02-29", "2026-13-01",
    "2026-12-24T00:00", "20261224", "2026-W52-4", "2026-1-01",
])
def test_invalid_daily_date(value):
    assert parse_forecast_timestamp(value, "date") is None


@pytest.mark.parametrize("value,offset,expected", [
    ("2026-12-24T12:00", 0, "2026-12-24T12:00:00+00:00"),
    ("2026-12-24T00:00", 36000, "2026-12-23T14:00:00+00:00"),
    ("2026-12-24T23:00", -12600, "2026-12-25T02:30:00+00:00"),
    ("2026-12-24T12:00Z", None, "2026-12-24T12:00:00+00:00"),
    ("2026-12-24T00:00+14:30", None, "2026-12-23T09:30:00+00:00"),
    ("2026-12-24T00:00-03:30", True, "2026-12-24T03:30:00+00:00"),
    ("2026-12-24T12:00:01.123456Z", 999999, "2026-12-24T12:00:01.123456+00:00"),
    # ISO responses use one fixed offset across DST, not the zone's later offset.
    ("2027-03-28T03:00", 3600, "2027-03-28T02:00:00+00:00"),
    ("2027-10-31T02:30", 7200, "2027-10-31T00:30:00+00:00"),
])
def test_hourly_instant(value, offset, expected):
    assert parse_forecast_timestamp(value, "datetime", offset) == datetime.fromisoformat(expected)


@pytest.mark.parametrize("offset", [None, True, False, 36000.0, "36000", [], {}, -86400, 86400, 10 ** 400])
def test_unknown_offset_cannot_place_naive_hour(offset):
    assert parse_forecast_timestamp("2026-12-24T12:00", "datetime", offset) is None


def test_valid_leap_day_does_not_require_hourly_offset():
    assert parse_forecast_timestamp("2028-02-29", "date", None) == datetime(2028, 2, 29, tzinfo=UTC)


def test_ordering_deduplicates_instants_and_keeps_first_row():
    first = {"datetime": "2026-12-24T12:00Z", "wave_height": 1}
    rows = [
        None, [], {}, {"datetime": False},
        {"datetime": "2026-12-24T13:00Z", "wave_height": 3}, first,
        {"datetime": "2026-12-24T22:00+10:00", "wave_height": 99},
    ]
    before = deepcopy(rows)
    actual = ordered_forecast(rows, "datetime", None)
    assert [row["wave_height"] for _, row in actual] == [1, 3]
    assert actual[0][1] is first
    assert [stamp.hour for stamp, _ in actual] == [12, 13]
    assert rows == before


def test_filtering_and_sorting_never_shift_ragged_measurements():
    block = {
        "time": ["2026-12-24T03:00Z", None, "2026-12-24T01:00Z",
                 "2026-12-24T01:00Z", "2026-12-24T02:00Z"],
        "wave_height": [3, 99, 1, 100, 2], "wave_period": [13, 99, 11],
    }
    before = deepcopy(block)
    assert CoastalConditionsCoordinator._parse_series(
        block, ["wave_height", "wave_period"], "datetime", None,
    ) == [
        {"datetime": "2026-12-24T01:00Z", "wave_height": 1, "wave_period": 11},
        {"datetime": "2026-12-24T02:00Z", "wave_height": 2},
        {"datetime": "2026-12-24T03:00Z", "wave_height": 3, "wave_period": 13},
    ]
    assert block == before


def test_daily_rows_require_calendar_dates_and_sort_without_losing_values():
    block = {
        "time": ["2026-12-25", "2026-02-29", "2026-12-24", "2026-12-24"],
        "wave_height_max": [2, 99, 1, 100],
    }
    assert CoastalConditionsCoordinator._parse_series(block, ["wave_height_max"], "date") == [
        {"date": "2026-12-24", "wave_height_max": 1},
        {"date": "2026-12-25", "wave_height_max": 2},
    ]


def test_upcoming_hours_use_instants_and_exclude_past_and_duplicate_rows(freezer):
    freezer.move_to("2026-12-24T14:00:00+00:00")
    times = ["2026-12-25T02:00", "bad", "2026-12-24T23:59",
             "2026-12-25T00:00", "2026-12-24T14:00Z", "2026-12-25T01:00"]
    rows = [{**GOOD, "datetime": stamp} for stamp in times]
    assert best_upcoming_window(rows, DEFAULT_SURF_OPTIONS, utc_offset_seconds=36000) == [
        {"datetime": "2026-12-25T00:00", "rating": "epic", "score": 100.0},
        {"datetime": "2026-12-25T01:00", "rating": "epic", "score": 100.0},
        {"datetime": "2026-12-25T02:00", "rating": "epic", "score": 100.0},
    ]


@pytest.mark.parametrize("top_n", [0, -1, True, False, 1.5, None, "3"])
def test_invalid_window_limit_is_empty(top_n):
    assert best_upcoming_window([{**GOOD, "datetime": "2026-12-24T12:00"}],
                                DEFAULT_SURF_OPTIONS, top_n=top_n) == []


@pytest.mark.parametrize("forecast", [None, {}, "bad"])
def test_invalid_forecast_container_is_empty(forecast):
    assert best_upcoming_window(forecast, DEFAULT_SURF_OPTIONS) == []


async def test_real_forecasts_filter_bad_times_recover_and_expire(hass, loaded_entry, http, marine_payload, freezer):
    freezer.move_to("2026-12-24T00:00:00+00:00")
    coordinator = loaded_entry.runtime_data
    rating_id = entity_id(hass, "sensor", "surf_rating")
    height_id = entity_id(hass, "sensor", "wave_height")
    good_id = entity_id(hass, "binary_sensor", "good_surf")
    payload = deepcopy(marine_payload)
    payload["current"]["time"] = datetime.now(UTC).isoformat(timespec="minutes")
    payload["hourly"] = {"time": [None, {}, "bad"], "wave_height": [1, 2, 3]}
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert float(hass.states.get(height_id).state) == pytest.approx(1.4)
    assert hass.states.get(good_id).state == "on"
    assert hass.states.get(rating_id).attributes["next_good_window"] == []
    assert hass.states.get(height_id).attributes["hourly_forecast"] == []

    times = ["2026-12-24T11:00", "2026-12-24T09:00", "2026-12-24T10:00"]
    payload["hourly"] = {"time": times, **{key: [value] * 3 for key, value in GOOD.items()}}
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [row["datetime"] for row in hass.states.get(rating_id).attributes["next_good_window"]] == [
        "2026-12-24T10:00", "2026-12-24T11:00",
    ]
    assert [row["datetime"] for row in hass.states.get(height_id).attributes["hourly_forecast"]] == sorted(times)
    freezer.move_to("2026-12-24T00:30:00+00:00")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [row["datetime"] for row in hass.states.get(rating_id).attributes["next_good_window"]] == ["2026-12-24T11:00"]


@pytest.mark.parametrize("offset", [None, True, "36000", 86400])
async def test_missing_or_invalid_response_offset_preserves_current(hass, entry, http, offset):
    payload = {
        "current": {"time": "2026-12-20T14:00Z", **GOOD}, "utc_offset_seconds": offset,
        "hourly": {"time": ["2026-12-24T12:00", "2026-12-24T13:00Z"],
                   "wave_height": [1.4, 1.5]},
    }
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    actual = await CoastalConditionsCoordinator(hass, entry)._async_update_data()
    assert actual["wave_height"] == 1.4
    assert actual["hourly_forecast"] == [{"datetime": "2026-12-24T13:00Z", "wave_height": 1.5}]


async def test_provider_fixed_offset_is_used_across_dst(hass, loaded_entry, http, marine_payload, freezer):
    freezer.move_to("2027-03-28T01:30:00+00:00")
    payload = deepcopy(marine_payload)
    payload["current"]["time"] = datetime.now(UTC).isoformat(timespec="minutes")
    payload.update(timezone="Europe/Rome", utc_offset_seconds=3600)
    payload["hourly"] = {"time": ["2027-03-28T03:00"], **{key: [value] for key, value in GOOD.items()}}
    http[1].json.side_effect = None
    http[1].json.return_value = payload
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    rating = hass.states.get(entity_id(hass, "sensor", "surf_rating"))
    assert rating.attributes["next_good_window"] == [
        {"datetime": "2027-03-28T03:00", "rating": "epic", "score": 100.0},
    ]
