"""The MetNet.hu integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import MetnetConfigEntry, MetnetCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MetnetConfigEntry) -> bool:
    """Set up one place from a config entry."""
    coordinator = MetnetCoordinator(hass, entry)
    entry.runtime_data = coordinator
    # Do not block setup on the first fetch: the shared rate limiter may hold
    # it back for up to a minute per configured place. Entities stay
    # unavailable until the first answer arrives.
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), f"metnet first refresh {entry.title}"
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: MetnetConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MetnetConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
