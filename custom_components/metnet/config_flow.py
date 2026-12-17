"""Config flow for MetNet.hu: one config entry per settlement."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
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
    TextSelector,
)

from .api import ATTRIBUTION_URL, MAX_SEARCH_RESULTS, MetnetClient, MetnetConnectionError, MetnetError, Place
from .const import (
    CONF_PLACE,
    CONF_REGION,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
)
from .coordinator import get_limiter

_LOGGER = logging.getLogger(__name__)

CONF_QUERY = "query"


def _unique_id(place: Place) -> str:
    return f"{place.name}|{place.region or ''}"


class MetnetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Search a settlement, pick it, confirm its nearest station."""

    VERSION = 1

    def __init__(self) -> None:
        self._places: list[Place] = []
        self._place: Place | None = None
        self._client: MetnetClient | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MetnetOptionsFlow()

    @property
    def client(self) -> MetnetClient:
        if self._client is None:
            # Setup is interactive and rare: send at once, but let the shared
            # limiter know so the next poll keeps its distance.
            self._client = MetnetClient(async_get_clientsession(self.hass))
        get_limiter(self.hass).note_request()
        return self._client

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a settlement name; empty means the Home Assistant location."""
        errors: dict[str, str] = {}
        if user_input is not None:
            query = (user_input.get(CONF_QUERY) or "").strip()
            try:
                if query:
                    places = await self.client.async_search_places(query)
                else:
                    places = await self.client.async_nearest_places(
                        self.hass.config.latitude, self.hass.config.longitude
                    )
            except MetnetConnectionError:
                errors["base"] = "cannot_connect"
            except MetnetError:
                errors[CONF_QUERY] = "no_place"
            else:
                exact = [p for p in places if p.name.casefold() == query.casefold()]
                self._places = exact if len(exact) == 1 else places
                if not self._places:
                    errors[CONF_QUERY] = "no_place"
                elif len(self._places) == 1:
                    self._place = self._places[0]
                    return await self.async_step_confirm()
                else:
                    return await self.async_step_pick()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_QUERY): TextSelector()}), user_input
            ),
            errors=errors,
            description_placeholders={
                "source_url": ATTRIBUTION_URL,
                "max_results": str(MAX_SEARCH_RESULTS),
            },
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Several settlements matched: pick one, or search again."""
        errors: dict[str, str] = {}
        if user_input is not None:
            query = (user_input.get(CONF_QUERY) or "").strip()
            if query:
                # A new search from the same form (the list is capped by the API).
                return await self.async_step_user({CONF_QUERY: query})
            by_id = {_unique_id(p): p for p in self._places}
            if (choice := user_input.get(CONF_PLACE)) in by_id:
                self._place = by_id[choice]
                return await self.async_step_confirm()
            errors["base"] = "pick_or_search"

        options = [SelectOptionDict(value=_unique_id(p), label=p.label) for p in self._places]
        return self.async_show_form(
            step_id="pick",
            description_placeholders={"max_results": str(MAX_SEARCH_RESULTS)},
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_PLACE): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                    ),
                    vol.Optional(CONF_QUERY): TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the nearest station and its current reading, then create the entry."""
        assert self._place is not None
        place = self._place
        await self.async_set_unique_id(_unique_id(place))
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(
                title=place.name,
                data={
                    CONF_PLACE: place.name,
                    CONF_REGION: place.region,
                    CONF_LATITUDE: place.latitude,
                    CONF_LONGITUDE: place.longitude,
                },
            )

        try:
            current = await self.client.async_get_current(place.latitude, place.longitude)
        except MetnetConnectionError:
            return self.async_abort(reason="cannot_connect")
        except MetnetError:
            _LOGGER.exception("Unexpected answer from the MetNet API")
            return self.async_abort(reason="unknown")

        st = current.station
        if st is None:
            return self.async_abort(reason="no_station")

        def fmt(value: float | None, unit: str) -> str:
            return "–" if value is None else f"{value:g} {unit}"

        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "place": place.label,
                "station": st.name or "?",
                "distance": fmt(st.distance, "km"),
                "temperature": fmt(st.temperature, "°C"),
                "humidity": fmt(st.humidity, "%"),
                "source_url": ATTRIBUTION_URL,
            },
        )


class MetnetOptionsFlow(OptionsFlow):
    """Polling interval per place."""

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
