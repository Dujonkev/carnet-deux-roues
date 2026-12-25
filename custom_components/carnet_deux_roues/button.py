"""Bouton « Fait » de chaque échéance."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CarnetConfigEntry
from .entity import ReminderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute un bouton par échéance."""
    for key in entry.runtime_data.reminders:
        async_add_entities([DoneButton(entry.runtime_data, key, "done")], config_subentry_id=key)


class DoneButton(ReminderEntity, ButtonEntity):
    """Repart à zéro à partir d'aujourd'hui."""

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Nom de l'échéance, pour la carte."""
        return {"name": self.vehicle.entry.subentries[self.reminder_id].title}

    async def async_press(self) -> None:
        """Entretien fait."""
        self.vehicle.mark_done(self.reminder_id)
