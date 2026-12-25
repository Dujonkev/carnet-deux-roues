"""Capteurs « entretien à prévoir » et « pneus à vérifier »."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CarnetConfigEntry
from .const import WHEELS
from .entity import CarnetEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le capteur."""
    vehicle = entry.runtime_data
    async_add_entities([ToDoSensor(vehicle, "to_do")])
    if any(vehicle.has_tyre(wheel) for wheel in WHEELS):
        async_add_entities([TyreProblem(vehicle, "tyre_problem")])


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


class TyreProblem(CarnetEntity, BinarySensorEntity):
    """Allumé quand un pneu est trop bas, trop haut ou se dégonfle lentement."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        """Au moins un pneu ; inconnu tant que rien n'a été mesuré."""
        if all(tyre.pressure is None for tyre in self.vehicle.tyres.values()):
            return None
        return bool(self.vehicle.bad_tyres)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Lesquels, et pourquoi."""
        return {"tyres": self.vehicle.bad_tyres}
