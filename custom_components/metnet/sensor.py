"""Sensors for a metnet.hu station."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Observation
from .const import ATTRIBUTION, CONF_STATION_NAME, DOMAIN
from .coordinator import MetnetConfigEntry, MetnetCoordinator


@dataclass(frozen=True, kw_only=True)
class MetnetSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Observation], float | str | datetime | None]


SENSORS: tuple[MetnetSensorDescription, ...] = (
    MetnetSensorDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda o: o.temperature,
    ),
    MetnetSensorDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda o: o.humidity,
    ),
    MetnetSensorDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda o: o.dew_point,
    ),
    MetnetSensorDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda o: o.apparent_temperature,
    ),
    MetnetSensorDescription(
        key="pressure",
        translation_key="pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=1,
        value_fn=lambda o: o.pressure,
    ),
    MetnetSensorDescription(
        key="wind_speed",
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_speed,
    ),
    MetnetSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_gust,
    ),
    MetnetSensorDescription(
        key="wind_bearing",
        translation_key="wind_bearing",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_bearing,
    ),
    MetnetSensorDescription(
        key="precipitation_1h",
        translation_key="precipitation_1h",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
        value_fn=lambda o: o.precipitation_1h,
    ),
    MetnetSensorDescription(
        key="precipitation_24h",
        translation_key="precipitation_24h",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
        value_fn=lambda o: o.precipitation_24h,
    ),
    MetnetSensorDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda o: o.updated,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MetnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(MetnetSensor(coordinator, description) for description in SENSORS)


class MetnetSensor(CoordinatorEntity[MetnetCoordinator], SensorEntity):
    """One measurement of a station."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    entity_description: MetnetSensorDescription

    def __init__(self, coordinator: MetnetCoordinator, description: MetnetSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        sid = coordinator.station_id
        data = coordinator.data
        self._attr_unique_id = f"{sid}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(sid))},
            name=data.name or coordinator.config_entry.data.get(CONF_STATION_NAME) or f"MetNet {sid}",
            manufacturer=data.owner or "MetNet",
            model="Online állomás",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"https://www.metnet.hu/online-allomasok/allomas/{sid}",
        )

    @property
    def native_value(self) -> float | str | datetime | None:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.online is not False
