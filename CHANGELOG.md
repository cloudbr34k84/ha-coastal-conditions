# Changelog

## 3.1.0 - 2026-12-24

### Added

- Native Home Assistant map picker in the new-location setup dialog. Name a location, select a coastal point on the map or adjust its coordinates, then validate marine coverage and choose sensors.
- Keep the selected position and name after provider or coverage errors. Validate coordinate bounds on both supported HA versions before requesting marine data.

### Compatibility and validation

- Existing entries keep their flat latitude/longitude data, four-decimal coordinate identity, entity IDs, sensor selections, surf thresholds and reconfiguration behaviour. No schema migration or new dependency.
- Requires Home Assistant 2026.10.0 or newer. Tests on HA 2026.10.0 and 2026.12.3 enforce exact 100% line and branch coverage across every integration module, with HACS/Hassfest validation gating release publication.
- Update through HACS / Marketplace and restart Home Assistant. Roll back by downloading v3.0.2 and restarting; existing entry data remains compatible.

## 3.0.2 - 2026-12-24

### Fixed

- Validate surf thresholds without altering existing valid settings; prevent division by zero and non-finite scores.
- Validate API response structure and measurements; recover from malformed, missing or invalid data without manufacturing calm-water readings.
- Validate, align, sort and deduplicate forecast timestamps; omit past surf recommendation slots while keeping usable current readings.
- Reject missing or invalid current timestamps, readings older than two hours, and timestamps more than 15 minutes ahead; recover on the next valid poll.
- Restrict diagnostics to redacted entry identity, exception class, numeric measurements and forecast row counts. Omit names, addresses, coordinates, request URLs and arbitrary provider metadata.
- Correct the README: direct Queensland wave buoy observations are not implemented.

### Validation and installation

- Full offline regression suite and exact 100% line and branch coverage on Home Assistant 2026.10.0 and 2026.12.3, plus HACS and Hassfest validation, gate publication of the exact tested commit.
- Existing configurations, entity IDs, sensor selections and valid thresholds are preserved. Update through HACS / Marketplace and restart Home Assistant to load the new Python modules.
- Requires Home Assistant 2026.10.0 or newer. Roll back by downloading v3.0.1 through HACS / Marketplace and restarting; no configuration schema change is introduced.

## 3.0.1 - 2026-11-10

### Fixed

- Replace integration icons and logos with the supplied HA Coastal Conditions artwork, including standard and high-resolution assets with transparency.
- Use the current Coastal Conditions banner at the top of the README.

Existing `ha_coastal_conditions` configurations and entity IDs are unchanged. Requires Home Assistant 2026.10.0 or newer.

## 3.0.0 - 2026-11-10

### Changed

- Rename the integration to HA Coastal Conditions and domain to `ha_coastal_conditions`.
- Rename the GitHub repository, checkout, brand asset filenames and internal types.
- Update HACS metadata, installation instructions and repository links.
- Existing locations require recreation under the new domain; see the README.
