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
CONF_FRONT_SENSOR = "front_pressure_sensor"
CONF_REAR_SENSOR = "rear_pressure_sensor"
CONF_FRONT_TARGET = "front_target"
CONF_REAR_TARGET = "rear_target"
CONF_FULL_RANGE = "full_range"
CONF_PHOTO = "photo"
CONF_REMOVE_PHOTO = "remove_photo"
CONF_EVERY_KM = "every_km"
CONF_EVERY_MONTHS = "every_months"
CONF_LAST_KM = "last_km"
CONF_LAST_DATE = "last_date"
CONF_WARN_KM = "warn_km"
CONF_WARN_DAYS = "warn_days"

WHEEL_FRONT = "front"
WHEEL_REAR = "rear"
# Roue : (capteur choisi, pression visée).
WHEELS = {
    WHEEL_FRONT: (CONF_FRONT_SENSOR, CONF_FRONT_TARGET),
    WHEEL_REAR: (CONF_REAR_SENSOR, CONF_REAR_TARGET),
}

KIND_ELECTRIC = "electric"
KIND_FUEL = "fuel"
KIND_BIKE = "bike"

DEFAULT_WARN_KM = 300
DEFAULT_WARN_DAYS = 30

SERVICE_ADD_DISTANCE = "add_distance"
SERVICE_ADD_NOTE = "add_note"
SERVICE_REMOVE_NOTE = "remove_note"
SERVICE_MARK_DONE = "mark_done"
SERVICE_SET_ODOMETER = "set_odometer"
SERVICE_SET_TYRE = "set_tyre_pressure"
SERVICE_GET_VEHICLES = "get_vehicles"
