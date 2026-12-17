"""Data update coordinator for one metnet.hu station."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import MetnetClient, MetnetError, Observation
from .const import CONF_SCAN_INTERVAL, CONF_STATION_ID, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type MetnetConfigEntry = ConfigEntry[MetnetCoordinator]


class MetnetCoordinator(DataUpdateCoordinator[Observation]):
    """Polls one station page."""

    config_entry: MetnetConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MetnetConfigEntry) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL)
        interval = timedelta(minutes=minutes) if minutes else DEFAULT_SCAN_INTERVAL
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_STATION_ID]}",
            update_interval=interval,
        )
        self.station_id: int = entry.data[CONF_STATION_ID]
        self.client = MetnetClient(async_get_clientsession(hass))

    async def _async_update_data(self) -> Observation:
        try:
            return await self.client.async_get_observation(self.station_id)
        except MetnetError as err:
            raise UpdateFailed(str(err)) from err
