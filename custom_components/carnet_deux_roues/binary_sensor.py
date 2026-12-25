"""Capteur « entretien à prévoir »."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CarnetConfigEntry
from .entity import CarnetEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le capteur."""
    async_add_entities([ToDoSensor(entry.runtime_data, "to_do")])


class ToDoSensor(CarnetEntity, BinarySensorEntity):
    """Allumé quand une échéance approche ou est dépassée."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        """Au moins une échéance."""
        return bool(self.vehicle.to_do)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Lesquelles."""
        return {"reminders": self.vehicle.to_do}
