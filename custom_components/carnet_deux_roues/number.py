"""Relevé du compteur, à corriger quand on veut."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CarnetConfigEntry
from .entity import CarnetEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le relevé."""
    async_add_entities([OdometerNumber(entry.runtime_data, "set_odometer")])


class OdometerNumber(CarnetEntity, NumberEntity):
    """Kilométrage lu sur le deux-roues."""

    _attr_device_class = NumberDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_native_min_value = 0
    _attr_native_max_value = 999999
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def native_value(self) -> float:
        """Kilométrage actuel."""
        return round(self.vehicle.book.odometer)

    async def async_set_native_value(self, value: float) -> None:
        """Corrige le compteur."""
        self.vehicle.book.set_odometer(value, self.vehicle.today)
        self.vehicle.changed()
