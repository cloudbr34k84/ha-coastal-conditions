# Coastal Conditions offline regression suite

Run either requirement file in a separate Python 3.14 virtual environment:

    python -m pip install -r requirements_test_minimum.txt
    python -m pip check
    mkdir -p test-results
    python -m coverage run -m pytest tests/ --junitxml=test-results/pytest.xml
    python -m coverage json -o test-results/coverage.json
    python scripts/check_coverage.py test-results/coverage.json test-results/pytest.xml

Replace the requirement file with requirements_test_latest.txt for HA 2026.12.3.
Never install both HA test harnesses into the same environment.

The suite mocks the marine HTTP boundary, uses synthetic locations, and exercises
real Home Assistant config entries and entity/service registries. No live HA
instance is needed. The CI gate requires all production Python files, exact
100% line and branch coverage, and zero failed, skipped or xfailed tests.

## Known issues deliberately deferred pending production-code approval

- README describes Queensland buoy sensors absent from the audited source.
- The allowed maximum-wave-height value of zero can divide by zero in scoring.
- Empty/all-null current data can pass configuration validation.
- Non-object or malformed JSON is not comprehensively handled.
- Coordinator exception text is not redacted by diagnostics.
- The production code has not been reformatted or typed as part of this test-only
  change. Strict production lint/type gates require a separate baseline review.

These issues are not silently accepted as intended behaviour by assertions;
regression tests for the corrected behaviour should accompany approved fixes.
The generation of forecast attributes has one structurally unreachable branch
(`sensor.py`, 375→380): if a daily key exists without an hourly key, the latter
is filled from the required string sensor key; if neither key exists, the code
returns earlier. Therefore a valid sensor reaching line 375 always has an hourly
key. The strict gate deliberately remains red for this branch until approved
production cleanup; no coverage exclusions, invalid fake descriptors or test
patches are used to hide it.

The suite does not claim that 100% measured branch coverage proves all possible
inputs or defect-free production behaviour.
