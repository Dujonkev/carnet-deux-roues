"""Base commune des entités."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_KIND, DOMAIN
from .model import Reminder
from .vehicle import Vehicle


class CarnetEntity(Entity):
    """Entité du deux-roues."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, vehicle: Vehicle, key: str) -> None:
        self.vehicle = vehicle
        entry = vehicle.entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Carnet deux-roues",
            model={"electric": "Électrique", "fuel": "Essence"}.get(
                entry.options[CONF_KIND], "Vélo ou trottinette"
            ),
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """S'abonne au carnet."""
        self.vehicle.unique_ids.add(self.unique_id)
        self.async_on_remove(self.vehicle.async_listen(self.async_write_ha_state))


class ReminderEntity(CarnetEntity):
    """Entité d'une échéance, rattachée au même deux-roues."""

    def __init__(self, vehicle: Vehicle, reminder_id: str, key: str) -> None:
        super().__init__(vehicle, key)
        self.reminder_id = reminder_id
        self._attr_unique_id = f"{reminder_id}_{key}"
        self._attr_translation_placeholders = {"name": vehicle.entry.subentries[reminder_id].title}

    @property
    def reminder(self) -> Reminder:
        """Échéance suivie."""
        return self.vehicle.reminders[self.reminder_id]
