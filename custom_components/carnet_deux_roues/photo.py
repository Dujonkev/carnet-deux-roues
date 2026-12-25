"""Photo du deux-roues : réduite, sans position GPS, gardée dans Home Assistant."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR

from .const import DOMAIN

MAX_SIDE = 1280


class BadPhoto(Exception):
    """Le fichier n'est pas une image lisible."""


def photo_path(hass: HomeAssistant, name: str) -> Path:
    """Emplacement d'une photo enregistrée."""
    return Path(hass.config.path(STORAGE_DIR, f"{DOMAIN}_photos", Path(name).name))


def _save(hass: HomeAssistant, upload_id: str) -> str:
    from PIL import Image, ImageOps, UnidentifiedImageError

    name = f"{uuid4().hex}.jpg"
    path = photo_path(hass, name)
    with process_uploaded_file(hass, upload_id) as source:
        try:
            with Image.open(source) as image:
                # Une image neuve ne reprend pas les données EXIF, donc pas le lieu de la photo.
                picture = ImageOps.exif_transpose(image).convert("RGB")
                picture.thumbnail((MAX_SIDE, MAX_SIDE))
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as err:
            raise BadPhoto from err
    clean = Image.new("RGB", picture.size)
    clean.paste(picture)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean.save(path, "JPEG", quality=85)
    return name


async def async_save_photo(hass: HomeAssistant, upload_id: str) -> str:
    """Enregistre un envoi et renvoie son nom."""
    return await hass.async_add_executor_job(_save, hass, upload_id)


async def async_delete_photo(hass: HomeAssistant, name: str | None) -> None:
    """Efface une photo remplacée ou retirée."""
    if name:
        await hass.async_add_executor_job(lambda: photo_path(hass, name).unlink(missing_ok=True))
