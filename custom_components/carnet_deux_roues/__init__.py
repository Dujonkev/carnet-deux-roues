"""Carnet deux-roues : kilomètres, entretien, papiers et dépenses."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import (
    CONF_PHOTO,
    DOMAIN,
    PLATFORMS,
    SERVICE_ADD_DISTANCE,
    SERVICE_ADD_NOTE,
    SERVICE_GET_VEHICLES,
    SERVICE_MARK_DONE,
    SERVICE_REMOVE_NOTE,
    SERVICE_SET_ODOMETER,
    SERVICE_SET_TYRE,
    WHEELS,
)
from .frontend import async_register_card
from .model import MAX_JUMP
from .photo import async_delete_photo
from .vehicle import MAX_PRESSURE, Vehicle, store_for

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
REMOVE_NOTE_SCHEMA = vol.Schema(
    {vol.Required("device_id"): cv.string, vol.Required("note_id"): cv.string}
)
MARK_DONE_SCHEMA = vol.Schema(
    {vol.Required("device_id"): cv.string, vol.Required("reminder"): cv.string}
)
SET_ODOMETER_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required("odometer"): vol.All(vol.Coerce(float), vol.Range(min=0, max=999999)),
    }
)
SET_TYRE_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required("wheel"): vol.In(list(WHEELS)),
        vol.Required("pressure"): vol.All(vol.Coerce(float), vol.Range(min=0, max=MAX_PRESSURE)),
        vol.Optional("temperature"): vol.All(vol.Coerce(float), vol.Range(min=-50, max=150)),
        vol.Optional("battery"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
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

    @callback
    def remove_note(call: ServiceCall) -> None:
        vehicle = _vehicle(hass, call.data["device_id"])
        if not vehicle.book.remove_note(call.data["note_id"]):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_note")
        vehicle.changed()

    @callback
    def mark_done(call: ServiceCall) -> None:
        vehicle, wanted = _vehicle(hass, call.data["device_id"]), call.data["reminder"]
        for key in vehicle.reminders:
            if wanted in (key, vehicle.entry.subentries[key].title):
                vehicle.mark_done(key)
                return
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_reminder")

    @callback
    def set_odometer(call: ServiceCall) -> None:
        vehicle = _vehicle(hass, call.data["device_id"])
        vehicle.book.set_odometer(call.data["odometer"], vehicle.today)
        vehicle.changed()

    @callback
    def set_tyre(call: ServiceCall) -> None:
        _vehicle(hass, call.data["device_id"]).set_tyre(
            call.data["wheel"],
            call.data["pressure"],
            call.data.get("temperature"),
            call.data.get("battery"),
        )

    @callback
    def get_vehicles(call: ServiceCall) -> ServiceResponse:
        registry, found = dr.async_get(hass), []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            device = _own_device(registry, entry.entry_id)
            if device:
                found.append({"device_id": device.id, **entry.runtime_data.summary()})
        return {"vehicles": found}

    for name, action, schema in (
        (SERVICE_REMOVE_NOTE, remove_note, REMOVE_NOTE_SCHEMA),
        (SERVICE_MARK_DONE, mark_done, MARK_DONE_SCHEMA),
        (SERVICE_SET_ODOMETER, set_odometer, SET_ODOMETER_SCHEMA),
        (SERVICE_SET_TYRE, set_tyre, SET_TYRE_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, action, schema=schema)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_VEHICLES,
        get_vehicles,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_DISTANCE, add_distance, schema=ADD_DISTANCE_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ADD_NOTE, add_note, schema=ADD_NOTE_SCHEMA)
    return True


def _own_device(registry: dr.DeviceRegistry, entry_id: str) -> dr.DeviceEntry | None:
    """Appareil du carnet, sans l'API `async_get_device` dépréciée en HA 2027.1."""
    identifier = (DOMAIN, entry_id)
    if hasattr(registry, "async_get_device_by_identifier"):
        return registry.async_get_device_by_identifier(identifier, entry_id)
    return registry.async_get_device(identifiers={identifier})


def _device_entry_ids(device: dr.DeviceEntry | None) -> tuple[str, ...]:
    """Entrées de configuration d'un appareil (une seule depuis HA 2027.1)."""
    if device is None:
        return ()
    if (entry_id := getattr(device, "config_entry_id", None)) is not None:
        return (entry_id,)
    return tuple(device.config_entries)


def _vehicle(hass: HomeAssistant, device_id: str) -> Vehicle:
    device = dr.async_get(hass).async_get(device_id)
    for entry_id in _device_entry_ids(device):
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
