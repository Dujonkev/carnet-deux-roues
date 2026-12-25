"""Constantes du Carnet deux-roues."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "carnet_deux_roues"
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SENSOR,
]

SUBENTRY_REMINDER = "reminder"

CONF_KIND = "kind"
CONF_ODOMETER = "odometer"
CONF_SOURCE = "distance_sensor"
CONF_BATTERY = "battery_sensor"
CONF_TRACKER = "tracker"
CONF_PHOTO = "photo"
CONF_REMOVE_PHOTO = "remove_photo"
CONF_EVERY_KM = "every_km"
CONF_EVERY_MONTHS = "every_months"
CONF_LAST_KM = "last_km"
CONF_LAST_DATE = "last_date"
CONF_WARN_KM = "warn_km"
CONF_WARN_DAYS = "warn_days"

KIND_ELECTRIC = "electric"
KIND_FUEL = "fuel"
KIND_BIKE = "bike"

DEFAULT_WARN_KM = 300
DEFAULT_WARN_DAYS = 30

SERVICE_ADD_DISTANCE = "add_distance"
SERVICE_ADD_NOTE = "add_note"
