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
- Coordinator exception text is not redacted by diagnostics.
- The production code has not been reformatted or typed as part of this change. Strict production lint/type gates require a separate baseline review.

These issues are not silently accepted as intended behaviour by assertions;
regression tests for the corrected behaviour should accompany approved fixes.
The previously unreachable hourly forecast guard in `sensor.py` was removed
with owner approval: if a daily key exists without an hourly key, the latter is
filled from the required string sensor key; if neither key exists, the code
returns earlier. The hourly forecast assignment is therefore unconditional
at that point. No coverage exclusions, invalid fake descriptors or test patches
are used to hide the branch.

Phase 2A fixes invalid surf thresholds. The maximum wave-height control now
starts at 0.1 m; equal positive minimum/maximum heights, zero minimum height
and legacy zero chop tolerance remain valid. Invalid stored thresholds are
left intact and cause the derived rating to be poor, score zero, and Good Surf
off until the affected settings are corrected. Rejected edits do not persist.

Phase 2B validates current and forecast measurements from Open-Meteo. Malformed
JSON or non-object envelopes fail cleanly; an empty, all-null or otherwise
unusable current block fails setup/update. Valid partial readings, including
zero and signed sea-level/temperature/barometer measurements, are retained;
invalid individual numeric readings become null without mutating the response.
Missing or invalid wind-wave height now produces a conservative derived rating
of poor, score zero, and Good Surf off; that hourly reading cannot qualify for
a good forecast window. Valid zero wind remains measured calm water. Valid raw
measurements and independent current/forecast readings remain available, and
the derived values recover on the next usable response. Tests cover invalid
types, missing/null wind, non-finite/overflowing values, negative magnitudes,
real integer/float zero, partial data, and current/forecast entity recovery.
Forecast timestamp validation and broader scoring policy remain Phase 2C.

The suite does not claim that 100% measured branch coverage proves all possible
inputs or defect-free production behaviour.
