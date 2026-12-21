"""Use the matching Home Assistant fixture package for each CI environment."""

from importlib.util import find_spec

if find_spec("pytest_homeassistant") is not None:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
else:
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

__all__ = ["MockConfigEntry", "async_fire_time_changed"]


def device_info_value(info, key):
    """Read legacy TypedDict (2026.10) or dataclass (2026.12) device info."""
    if isinstance(info, dict):
        return info[key]
    return getattr(info, key)
