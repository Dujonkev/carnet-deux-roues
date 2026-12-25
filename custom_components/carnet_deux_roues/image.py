"""Photo du deux-roues."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CarnetConfigEntry
from .const import CONF_PHOTO
from .entity import CarnetEntity
from .photo import photo_path
from .vehicle import Vehicle


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CarnetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute la photo si elle a été envoyée."""
    if name := entry.options.get(CONF_PHOTO):
        async_add_entities([VehiclePhoto(hass, entry.runtime_data, name)])


class VehiclePhoto(CarnetEntity, ImageEntity):
    """Image servie par Home Assistant."""

    _attr_content_type = "image/jpeg"

    def __init__(self, hass: HomeAssistant, vehicle: Vehicle, name: str) -> None:
        CarnetEntity.__init__(self, vehicle, "photo")
        ImageEntity.__init__(self, hass)
        self._path = photo_path(hass, name)
        self._attr_image_last_updated = dt_util.utcnow()

    def image(self) -> bytes | None:
        """Contenu du fichier."""
        try:
            return self._path.read_bytes()
        except OSError:
            return None
