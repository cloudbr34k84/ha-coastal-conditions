"""Independent numeric oracle and boundary cases for the surf heuristic."""

import pytest

from custom_components.ha_coastal_conditions.surf_score import (
    DEFAULT_SURF_OPTIONS, best_upcoming_window, invalid_surf_thresholds, score_conditions,
)

# Midpoint 1.4 m, threshold period 8 s, ideal period 14 s, chop limit 0.5.
BASE = {"wave_height": 1.4, "swell_wave_height": 1.0,
        "wave_period": 14.0, "wind_wave_height": 0.0}


@pytest.mark.parametrize("changes,rating,score,meets", [
    ({}, "epic", 100.0, True),
    ({"wave_height": None}, "poor", 0.0, False),
    ({"wave_period": None}, "poor", 0.0, False),
    ({"swell_wave_period": 14.0, "wave_period": None}, "epic", 100.0, True),
    ({"swell_wave_period": 0}, "epic", 100.0, True),
    ({"wave_height": 0.8, "wave_period": 8.0, "wind_wave_height": 0.5}, "poor", 12.5, True),
    ({"wave_height": 2.0, "wave_period": 8.0, "wind_wave_height": 0.5}, "poor", 12.5, True),
    ({"wave_height": 0.4, "wave_period": 4.0, "wind_wave_height": 1.0}, "poor", 10.0, False),
    ({"wave_height": 3.0, "wind_wave_height": 1.0}, "fair", 45.0, False),
    ({"wave_height": 4.5, "wind_wave_height": 1.0}, "fair", 35.0, False),
    ({"wave_period": 8.0, "wind_wave_height": 0.4}, "good", 55.0, True),
    ({"wind_wave_height": 1.0}, "epic", 75.0, False),
    ({"wave_period": 5.0, "wind_wave_height": 1.0}, "fair", 48.8, False),
    ({"wave_period": 18.0}, "epic", 100.0, True),
    ({"wave_height": 0.0, "swell_wave_height": 0.0, "wave_period": 4.0}, "poor", 0.0, False),
    ({"swell_wave_height": None, "wind_wave_height": 0.0}, "epic", 100.0, True),
    ({"wind_wave_height": None}, "epic", 100.0, True),
])
def test_score(changes, rating, score, meets):
    actual_rating, actual_score, actual_meets = score_conditions(
        {**BASE, **changes}, DEFAULT_SURF_OPTIONS
    )
    assert actual_rating == rating
    assert actual_score == pytest.approx(score)
    assert actual_meets is meets
    assert 0 <= actual_score <= 100


def test_legacy_zero_chop_ratio():
    # A legacy stored value outside today's number-entity range must not divide by zero.
    options = {**DEFAULT_SURF_OPTIONS, "max_chop_ratio": 0}
    assert score_conditions(BASE, options) == ("epic", 75.0, True)


@pytest.mark.parametrize("options,meets", [
    ({"min_wave_height": 1.5}, False),
    ({"max_wave_height": 1.3}, False),
    ({"min_period": 15.0}, False),
    ({"min_wave_height": 1.4, "max_wave_height": 1.4}, True),
])
def test_custom_thresholds(options, meets):
    _, score, actual = score_conditions(BASE, {**DEFAULT_SURF_OPTIONS, **options})
    assert actual is meets
    assert 0 <= score <= 100


def test_next_qualifying_hours_in_chronological_order():
    forecast = [
        {**BASE, "datetime": "2026-12-21T00:00", "wave_height": 0.1},
        {**BASE, "datetime": "2026-12-21T01:00", "wave_period": 8.0},
        {**BASE, "datetime": "2026-12-21T02:00", "wind_wave_height": 1.0},
        {**BASE, "datetime": "2026-12-21T03:00"},
        {**BASE, "datetime": "2026-12-21T04:00"},
        {**BASE, "datetime": "2026-12-21T05:00"},
    ]
    assert best_upcoming_window(forecast, DEFAULT_SURF_OPTIONS) == [
        {"datetime": "2026-12-21T01:00", "rating": "good", "score": 65.0},
        {"datetime": "2026-12-21T03:00", "rating": "epic", "score": 100.0},
        {"datetime": "2026-12-21T04:00", "rating": "epic", "score": 100.0},
    ]
    assert len(best_upcoming_window(forecast, DEFAULT_SURF_OPTIONS, top_n=1)) == 1
    assert len(best_upcoming_window(forecast, DEFAULT_SURF_OPTIONS, top_n=10)) == 4


def test_no_qualifying_hours():
    assert best_upcoming_window([], DEFAULT_SURF_OPTIONS) == []
    assert best_upcoming_window([{"wave_height": None}], DEFAULT_SURF_OPTIONS) == []

@pytest.mark.parametrize("changes,invalid", [
    ({"max_wave_height": 0.0}, {"max_wave_height"}),
    ({"min_period": 0.0}, {"min_period"}),
    ({"min_wave_height": -0.1}, {"min_wave_height"}),
    ({"max_wave_height": -1.0}, {"max_wave_height"}),
    ({"min_period": -1.0}, {"min_period"}),
    ({"max_chop_ratio": -0.1}, {"max_chop_ratio"}),
    ({"min_wave_height": 3.0}, {"min_wave_height", "max_wave_height"}),
    ({"max_wave_height": 0.5}, {"min_wave_height", "max_wave_height"}),
    ({"max_wave_height": float("nan")}, {"max_wave_height"}),
    ({"min_period": float("inf")}, {"min_period"}),
    ({"min_wave_height": None}, {"min_wave_height"}),
    ({"max_chop_ratio": "0.5"}, {"max_chop_ratio"}),
    ({"max_wave_height": True}, {"max_wave_height"}),
    ({"max_wave_height": 0.0, "min_period": 0.0}, {"max_wave_height", "min_period"}),
])
def test_invalid_legacy_thresholds(changes, invalid):
    options = {**DEFAULT_SURF_OPTIONS, **changes}
    before = dict(options)
    assert invalid_surf_thresholds(options) == invalid
    assert score_conditions(BASE, options) == ("poor", 0.0, False)
    assert best_upcoming_window([{**BASE, "datetime": "2026-12-21T00:00"}], options) == []
    assert options == before


@pytest.mark.parametrize("changes", [
    {"min_wave_height": 0.0},
    {"min_wave_height": 0.0, "max_wave_height": 0.1},
    {"min_wave_height": 1.4, "max_wave_height": 1.4},
    {"max_chop_ratio": 0.0},
    {"min_period": 1.0},
])
def test_valid_threshold_boundaries(changes):
    options = {**DEFAULT_SURF_OPTIONS, **changes}
    assert invalid_surf_thresholds(options) == set()
    _, score, _ = score_conditions(BASE, options)
    assert 0 <= score <= 100


def test_zero_minimum_height_does_not_divide_negative_reading():
    options = {**DEFAULT_SURF_OPTIONS, "min_wave_height": 0}
    assert score_conditions({**BASE, "wave_height": -0.1}, options) == ("poor", 0.0, False)
    assert invalid_surf_thresholds(options) == set()
