"""Config flow for metnet.hu: one config entry per station."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import MetnetClient, MetnetConnectionError, MetnetError, Station
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_STATION_ID,
    CONF_STATION_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)

CONF_STATIONS = "stations"


def _station_id_from_input(value: str) -> int | None:
    """Accept '487', '487-m6-...' or a full metnet.hu station URL."""
    if m := re.search(r"(?:allomas/)?(\d+)(?:-[^/?#]*)?/?(?:[?#].*)?$", value.strip()):
        return int(m.group(1))
    return None


class MetnetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick one or more stations; each becomes its own config entry."""

    VERSION = 1

    def __init__(self) -> None:
        self._stations: dict[int, Station] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MetnetOptionsFlow()

    async def _load_stations(self) -> None:
        client = MetnetClient(async_get_clientsession(self.hass))
        self._stations = {s.id: s for s in await client.async_get_stations()}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if not self._stations:
            try:
                await self._load_stations()
            except MetnetConnectionError:
                return self.async_abort(reason="cannot_connect")
            except MetnetError:
                _LOGGER.exception("Could not parse the metnet.hu station list")
                return self.async_abort(reason="unknown")

        configured = {
            entry.data[CONF_STATION_ID] for entry in self._async_current_entries(include_ignore=False)
        }

        if user_input is not None:
            selected: list[int] = []
            for raw in user_input.get(CONF_STATIONS, []):
                sid = _station_id_from_input(str(raw))
                if sid is None:
                    errors[CONF_STATIONS] = "invalid_station"
                    break
                if sid not in configured:
                    selected.append(sid)
            if not errors and not selected:
                errors[CONF_STATIONS] = "no_new_station"

            if not errors:
                client = MetnetClient(async_get_clientsession(self.hass))
                checked: list[tuple[int, str]] = []
                for sid in selected:
                    try:
                        obs = await client.async_get_observation(sid)
                    except MetnetConnectionError:
                        errors["base"] = "cannot_connect"
                        break
                    except MetnetError:
                        errors[CONF_STATIONS] = "invalid_station"
                        break
                    name = obs.name or (self._stations[sid].name if sid in self._stations else str(sid))
                    checked.append((sid, name))

            if not errors:
                # Extra stations are created through the import step, so that
                # every station is its own entry (own device, own options).
                for sid, name in checked[1:]:
                    self.hass.async_create_task(
                        self.hass.config_entries.flow.async_init(
                            DOMAIN,
                            context={"source": "import"},
                            data={CONF_STATION_ID: sid, CONF_STATION_NAME: name},
                        )
                    )
                sid, name = checked[0]
                await self.async_set_unique_id(str(sid))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name, data={CONF_STATION_ID: sid, CONF_STATION_NAME: name}
                )

        options = [
            SelectOptionDict(value=str(s.id), label=f"{s.name} ({s.id})")
            for s in self._stations.values()
            if s.id not in configured
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_STATIONS): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        multiple=True,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"count": str(len(self._stations))},
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Create an entry for an extra station picked in the user step."""
        await self.async_set_unique_id(str(import_data[CONF_STATION_ID]))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=import_data[CONF_STATION_NAME], data=import_data)


class MetnetOptionsFlow(OptionsFlow):
    """Polling interval per station."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])}
            )
        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, int(DEFAULT_SCAN_INTERVAL.total_seconds() // 60)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_MINUTES,
                            max=MAX_SCAN_INTERVAL_MINUTES,
                            step=1,
                            unit_of_measurement="min",
                            mode=NumberSelectorMode.BOX,
                        )
                    )
                }
            ),
        )
