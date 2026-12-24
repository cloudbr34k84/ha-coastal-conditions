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

Phase 2C validates canonical calendar dates and hourly ISO timestamps, rejects
invalid clock/offset components, and preserves timestamp/measurement alignment
before sorting and deduplicating by UTC instant (first duplicate wins). Naive
hours require the provider's fixed `utc_offset_seconds`; aware timestamps carry
their own offset. Missing/invalid forecast metadata cannot discard valid current
readings. Recommendation windows omit malformed and past instants, retain original
timestamp strings, and recover when forecasts become usable. Tests cover UTC day
rollover, explicit offsets, request-wide offsets across DST, missing offset metadata,
ragged arrays, invalid times, duplicates, sorting, expiry and real entity recovery.

Scoring validates all consumed numeric inputs, preserves the distinction between
measured zero and missing data, and rejects flat waves or zero periods for derived
good-surf results. Invalid swell measurements may fall back to valid combined-wave
measurements, but a measured zero swell period does not. Missing/overflowing
thresholds fail without mutation, and stable arithmetic keeps finite scores in
0–100 even for extreme valid numbers. Legacy zero chop tolerance, equal height
bounds, zero minimum height and measured zero wind remain supported.

The synthetic forecast suite uses a fixed UTC clock so future/past tests remain
deterministic. Timestamp-specific tests move that clock explicitly. Current-data
freshness tests separately enforce the two-hour age and 15-minute future limits,
invalid/missing timestamps, explicit and provider offsets, setup retries, real
entity unavailability and recovery. Privacy tests inject nested sentinel secrets
into configuration, names, provider metadata, forecasts, measurements and exception
URLs; diagnostics must omit them without mutating runtime data.

The suite does not claim that 100% measured branch coverage proves all possible
inputs or defect-free production behaviour.

The v3.1 map-picker tests check native selector serialization and defaults,
coordinate bounds on both HA versions, malformed input, retained positions after
network/coverage errors, repositioning and retry, rounded duplicate detection,
flat stored coordinates, real entity creation and unchanged existing-entry
reconfiguration, selections, IDs and thresholds. Production UI checks open and
cancel the setup flow without creating test locations.
