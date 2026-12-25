"""Carnet deux-roues : kilomètres, entretien, papiers et dépenses."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import CONF_PHOTO, DOMAIN, PLATFORMS, SERVICE_ADD_DISTANCE, SERVICE_ADD_NOTE
from .frontend import async_register_card
from .model import MAX_JUMP
from .photo import async_delete_photo
from .vehicle import Vehicle, store_for

type CarnetConfigEntry = ConfigEntry[Vehicle]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ADD_DISTANCE_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required("distance"): vol.All(
            vol.Coerce(float), vol.Range(min=0, min_included=False, max=MAX_JUMP)
        ),
    }
)
ADD_NOTE_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required("text"): vol.All(cv.string, vol.Length(min=1, max=200)),
        vol.Optional("kind", default="other"): vol.In(["repair", "energy", "gear", "other"]),
        vol.Optional("cost", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=100000)),
        vol.Optional("date"): cv.date,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Déclare la carte et l'action une seule fois."""
    await async_register_card(hass)

    @callback
    def add_note(call: ServiceCall) -> None:
        vehicle = _vehicle(hass, call.data["device_id"])
        vehicle.book.note(
            call.data.get("date", vehicle.today),
            call.data["kind"],
            call.data["text"],
            round(call.data["cost"], 2),
        )
        vehicle.changed()

    @callback
    def add_distance(call: ServiceCall) -> None:
        vehicle = _vehicle(hass, call.data["device_id"])
        # Un capteur de distance choisi compte déjà les mêmes kilomètres.
        if vehicle.source:
            return
        vehicle.book.ride(call.data["distance"], vehicle.today)
        vehicle.changed()

    hass.services.async_register(
        DOMAIN, SERVICE_ADD_DISTANCE, add_distance, schema=ADD_DISTANCE_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ADD_NOTE, add_note, schema=ADD_NOTE_SCHEMA)
    return True


def _vehicle(hass: HomeAssistant, device_id: str) -> Vehicle:
    device = dr.async_get(hass).async_get(device_id)
    for entry_id in device.config_entries if device else ():
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == DOMAIN and entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_vehicle")


async def async_setup_entry(hass: HomeAssistant, entry: CarnetConfigEntry) -> bool:
    """Ouvre le carnet d'un deux-roues."""
    vehicle = Vehicle(hass, entry)
    await vehicle.async_start()
    entry.runtime_data = vehicle
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_deleted_reminders(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


def _remove_deleted_reminders(hass: HomeAssistant, entry: CarnetConfigEntry) -> None:
    """Retire les entités d'une échéance supprimée ou d'un capteur qui n'est plus choisi."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in entry.runtime_data.unique_ids:
            registry.async_remove(entity.entity_id)


async def _async_reload(hass: HomeAssistant, entry: CarnetConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CarnetConfigEntry) -> bool:
    """Ferme le carnet."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CarnetConfigEntry) -> None:
    """Efface le carnet."""
    await store_for(hass, entry.entry_id).async_remove()
    await async_delete_photo(hass, entry.options.get(CONF_PHOTO))
