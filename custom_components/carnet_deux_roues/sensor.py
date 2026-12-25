"""Capteurs du carnet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfPressure
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CarnetConfigEntry
from .const import WHEELS
from .entity import CarnetEntity, ReminderEntity
from .model import Status
from .vehicle import Vehicle


@dataclass(frozen=True, kw_only=True)
class CarnetSensorDescription(SensorEntityDescription):
    """Capteur et façon de lire sa valeur."""

    value: Callable[[Vehicle], Any]
    exists: Callable[[Vehicle], bool] = lambda vehicle: True
    attributes: Callable[[Vehicle], dict[str, Any]] | None = None


def _next_name(vehicle: Vehicle) -> str | None:
    key = vehicle.next_reminder
    return vehicle.entry.subentries[key].title if key else None


def _next_attributes(vehicle: Vehicle) -> dict[str, Any]:
    key = vehicle.next_reminder
    if key is None:
        return {}
    reminder = vehicle.reminders[key]
    return {
        "status": vehicle.status(key),
        "remaining_km": reminder.remaining_km(vehicle.book.odometer),
        "remaining_days": reminder.remaining_days(vehicle.today),
        "expected_date": vehicle.expected(key),
    }


KM = UnitOfLength.KILOMETERS

SENSORS = (
    CarnetSensorDescription(
        key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=KM,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value=lambda vehicle: vehicle.book.odometer,
    ),
    CarnetSensorDescription(
        key="month_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=KM,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        value=lambda vehicle: vehicle.book.month_km(vehicle.today),
    ),
    CarnetSensorDescription(
        key="year_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=KM,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        value=lambda vehicle: vehicle.book.year_km(vehicle.today),
        attributes=lambda vehicle: {"months": vehicle.book.months(vehicle.today)},
    ),
    CarnetSensorDescription(
        key="cost_per_km",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value=lambda vehicle: vehicle.book.cost_per_km(vehicle.today),
    ),
    CarnetSensorDescription(
        key="range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=KM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda vehicle: vehicle.range_km,
        exists=lambda vehicle: bool(vehicle.full_range and vehicle.battery_sensor),
    ),
    CarnetSensorDescription(
        key="daily_average",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=KM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda vehicle: vehicle.book.per_day(vehicle.today),
    ),
    CarnetSensorDescription(
        key="year_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value=lambda vehicle: vehicle.book.year_cost(vehicle.today),
        attributes=lambda vehicle: {"log": vehicle.book.log[:20]},
    ),
    CarnetSensorDescription(key="next", value=_next_name, attributes=_next_attributes),
    CarnetSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda vehicle: vehicle.battery,
        exists=lambda vehicle: vehicle.battery_sensor is not None,
    ),
    CarnetSensorDescription(
        key="location",
        value=lambda vehicle: vehicle.location,
        exists=lambda vehicle: vehicle.tracker is not None,
        attributes=lambda vehicle: {"tracker": vehicle.tracker},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs du deux-roues, puis ceux de chaque échéance."""
    vehicle = entry.runtime_data
    currency = hass.config.currency
    async_add_entities(
        CarnetSensor(vehicle, item, currency) for item in SENSORS if item.exists(vehicle)
    )
    async_add_entities(TyreSensor(vehicle, wheel) for wheel in WHEELS if vehicle.has_tyre(wheel))
    # Sans sous-entrée : un appareil n'appartient qu'à une seule, et toutes partagent le deux-roues.
    async_add_entities(ReminderSensor(vehicle, key, "reminder") for key in vehicle.reminders)


class CarnetSensor(CarnetEntity, SensorEntity):
    """Un capteur du deux-roues."""

    entity_description: CarnetSensorDescription
    _unrecorded_attributes = frozenset({"log", "months"})

    def __init__(
        self, vehicle: Vehicle, description: CarnetSensorDescription, currency: str
    ) -> None:
        super().__init__(vehicle, description.key)
        self.entity_description = description
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_native_unit_of_measurement = currency
        elif description.key == "cost_per_km":
            self._attr_native_unit_of_measurement = f"{currency}/km"

    @property
    def native_value(self) -> Any:
        """Valeur actuelle."""
        return self.entity_description.value(self.vehicle)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Détails éventuels."""
        attributes = self.entity_description.attributes
        return attributes(self.vehicle) if attributes else None


class TyreSensor(CarnetEntity, SensorEntity):
    """Dernière pression connue d'un pneu."""

    _attr_device_class = SensorDeviceClass.PRESSURE
    _attr_native_unit_of_measurement = UnitOfPressure.BAR
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, vehicle: Vehicle, wheel: str) -> None:
        super().__init__(vehicle, f"{wheel}_tyre")
        self.wheel = wheel

    @property
    def native_value(self) -> float | None:
        """Pression, en bars."""
        return self.vehicle.tyres[self.wheel].pressure

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Pression visée, état, et date de la mesure : elle peut être ancienne."""
        tyre = self.vehicle.tyres[self.wheel]
        return {
            "status": self.vehicle.tyre_status(self.wheel),
            "target": self.vehicle.targets[self.wheel],
            "measured_at": tyre.measured,
            "temperature": tyre.temperature,
            "sensor_battery": tyre.battery,
            "loss_per_week": tyre.loss_per_week,
        }


class ReminderSensor(ReminderEntity, SensorEntity):
    """État d'une échéance."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [status.value for status in Status]

    @property
    def native_value(self) -> str:
        """À jour, bientôt ou dépassé."""
        return self.vehicle.status(self.reminder_id).value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Ce qu'il reste, en kilomètres et en jours."""
        odometer, today = self.vehicle.book.odometer, self.vehicle.today
        return {
            "name": self.vehicle.entry.subentries[self.reminder_id].title,
            "remaining_km": self.reminder.remaining_km(odometer),
            "remaining_days": self.reminder.remaining_days(today),
            "due_km": self.reminder.due_km,
            "due_date": self.reminder.due_date,
            "expected_date": self.vehicle.expected(self.reminder_id),
            "last_km": self.reminder.last_km,
            "last_date": self.reminder.last_date,
            "wear": self.reminder.wear(odometer, today),
        }
