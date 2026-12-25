"""Diagnostics : réglages et compteurs, sans le journal des dépenses."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from . import CarnetConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CarnetConfigEntry
) -> dict[str, Any]:
    """De quoi comprendre un mauvais calcul."""
    vehicle = entry.runtime_data
    book = vehicle.book.dump()
    book["log"] = len(book["log"])
    return {
        "options": dict(entry.options),
        "book": book,
        "tyres": {
            wheel: asdict(tyre) | {"status": vehicle.tyre_status(wheel)}
            for wheel, tyre in vehicle.tyres.items()
        },
        "reminders": [
            {
                "every_km": item.every_km,
                "every_months": item.every_months,
                "last_km": item.last_km,
                "last_date": item.last_date.isoformat(),
                "status": vehicle.status(key).value,
            }
            for key, item in vehicle.reminders.items()
        ],
    }
