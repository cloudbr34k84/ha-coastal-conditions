"""Remaining raw numeric inputs, zero semantics and finite arithmetic bounds."""

from math import isfinite

import pytest

from custom_components.ha_coastal_conditions.surf_score import (
    DEFAULT_SURF_OPTIONS, best_upcoming_window, invalid_surf_thresholds, score_conditions,
)

BASE = {"wave_height": 1.4, "swell_wave_height": 1, "wave_period": 14, "wind_wave_height": 0}
INVALID = [True, False, "1", "bad", [], {}, float("nan"), float("inf"), float("-inf"), -1, 10 ** 400]


@pytest.mark.parametrize("key", ["wave_height", "wave_period"])
@pytest.mark.parametrize("value", INVALID)
def test_invalid_required_measurement_cannot_score(key, value):
    assert score_conditions({**BASE, key: value}, DEFAULT_SURF_OPTIONS) == ("poor", 0.0, False)


@pytest.mark.parametrize("key", ["swell_wave_period", "swell_wave_height"])
@pytest.mark.parametrize("value", [None, *INVALID])
def test_invalid_optional_swell_uses_valid_wave_fallback(key, value):
    assert score_conditions({**BASE, key: value}, DEFAULT_SURF_OPTIONS) == ("epic", 100.0, True)


@pytest.mark.parametrize("changes", [
    {"wave_height": 0}, {"wave_height": 0.0}, {"wave_height": -0.0},
    {"wave_period": 0}, {"swell_wave_period": 0},
    {"swell_wave_period": 0.0, "wave_period": 14},
])
def test_flat_water_or_measured_zero_period_cannot_qualify(changes):
    options = {**DEFAULT_SURF_OPTIONS, "min_wave_height": 0}
    readings = {**BASE, **changes}
    assert score_conditions(readings, options) == ("poor", 0.0, False)
    assert best_upcoming_window([{**readings, "datetime": "2026-12-24T12:00"}], options) == []


@pytest.mark.parametrize("key", list(DEFAULT_SURF_OPTIONS))
def test_oversized_threshold_fails_without_overflow_or_mutation(key):
    options = {**DEFAULT_SURF_OPTIONS, key: 10 ** 400}
    before = dict(options)
    assert invalid_surf_thresholds(options) == {key}
    assert score_conditions(BASE, options) == ("poor", 0.0, False)
    assert options == before


@pytest.mark.parametrize("key", list(DEFAULT_SURF_OPTIONS))
def test_missing_threshold_fails_without_key_error(key):
    options = dict(DEFAULT_SURF_OPTIONS)
    del options[key]
    assert invalid_surf_thresholds(options) == {key}
    assert score_conditions(BASE, options) == ("poor", 0.0, False)


def test_finite_large_height_thresholds_do_not_overflow_midpoint():
    readings = {**BASE, "wave_height": 1.35e308}
    options = {**DEFAULT_SURF_OPTIONS, "min_wave_height": 1e308, "max_wave_height": 1.7e308}
    assert invalid_surf_thresholds(options) == set()
    assert score_conditions(readings, options) == ("epic", 100.0, True)


def test_finite_large_chop_threshold_does_not_overflow_twice_its_value():
    readings = {**BASE, "wind_wave_height": 1e308}
    options = {**DEFAULT_SURF_OPTIONS, "max_chop_ratio": 1e308}
    assert score_conditions(readings, options) == ("epic", 87.5, True)


@pytest.mark.parametrize("changes,thresholds", [
    ({"wave_height": 1e308}, {}),
    ({"swell_wave_height": 5e-324, "wind_wave_height": 1e308}, {}),
    ({"wave_period": 1e308}, {}),
    ({}, {"min_wave_height": 0, "max_wave_height": 5e-324}),
    ({}, {"max_chop_ratio": 5e-324}),
    ({}, {"min_period": 5e-324}),
])
def test_extreme_finite_inputs_keep_scores_finite_and_bounded(changes, thresholds):
    rating, score, meets = score_conditions({**BASE, **changes}, {**DEFAULT_SURF_OPTIONS, **thresholds})
    assert rating in {"poor", "fair", "good", "epic"}
    assert isfinite(score)
    assert 0 <= score <= 100
    assert isinstance(meets, bool)
