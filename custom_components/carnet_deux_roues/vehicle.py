"""Un deux-roues dans Home Assistant : lit le capteur de distance et enregistre le carnet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime
import math
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import (
    DistanceConverter,
    PressureConverter,
    TemperatureConverter,
)

from .const import (
    CONF_BATTERY,
    CONF_EVERY_KM,
    CONF_EVERY_MONTHS,
    CONF_FULL_RANGE,
    CONF_LAST_DATE,
    CONF_LAST_KM,
    CONF_ODOMETER,
    CONF_SOURCE,
    CONF_TRACKER,
    CONF_WARN_DAYS,
    CONF_WARN_KM,
    DEFAULT_WARN_DAYS,
    DEFAULT_WARN_KM,
    DOMAIN,
    SUBENTRY_REMINDER,
    WHEELS,
)
from .model import Logbook, Reminder, Status, Tyre, TyreStatus

# Au-delà, en bars, ce n'est pas un pneu de deux-roues.
MAX_PRESSURE = 15


def store_for(hass: HomeAssistant, entry_id: str) -> Store[dict]:
    """Fichier du carnet."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def number(state: State | None) -> float | None:
    """Valeur d'un capteur, ou None."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def converted(state: State | None, converter: type, unit: str) -> float | None:
    """Valeur d'un capteur dans l'unité voulue."""
    value = number(state)
    if state is None or value is None:
        return None
    source = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, unit)
    if source != unit and source in converter.VALID_UNITS:
        return converter.convert(value, source, unit)
    return value


class Vehicle:
    """Le carnet d'un deux-roues."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.source: str | None = entry.options.get(CONF_SOURCE)
        self.battery_sensor: str | None = entry.options.get(CONF_BATTERY)
        self.tracker: str | None = entry.options.get(CONF_TRACKER)
        self.book = Logbook(odometer=entry.data.get(CONF_ODOMETER, 0))
        self.full_range: float = entry.options.get(CONF_FULL_RANGE, 0)
        self.tyres = {wheel: Tyre() for wheel in WHEELS}
        self.targets: dict[str, float | None] = {}
        # Capteur suivi : (roue, capteurs de pression, température et pile du même appareil).
        self._tyre_sensors: dict[str, dict[str, str]] = {}
        for wheel, (sensor, target) in WHEELS.items():
            self.targets[wheel] = entry.options.get(target) or None
            if chosen := entry.options.get(sensor):
                self._tyre_sensors[wheel] = {"pressure": chosen, **self._siblings(chosen)}
        self.reminders: dict[str, Reminder] = {}
        # Dernière fois saisie à la main, telle qu'elle était au démarrage du carnet.
        self._typed: dict[str, list] = {}
        self.unique_ids: set[str] = set()
        self._store = store_for(hass, entry.entry_id)
        self._listeners: list[Callable[[], None]] = []

    @property
    def today(self) -> date:
        """Date locale."""
        return dt_util.now().date()

    async def async_start(self) -> None:
        """Relit le carnet et suit la distance."""
        data = await self._store.async_load() or {}
        done: dict[str, dict] = data.pop("done", {})
        for wheel, values in data.pop("tyres", {}).items():
            self.tyres[wheel] = Tyre(**values)
        # Un autre capteur de distance ne reprend pas où l'ancien s'est arrêté.
        if data.pop("source", self.source) != self.source:
            data["source_value"] = None
        if data:
            self.book = Logbook(**data)
            # Les lignes d'avant la 1.3 n'avaient pas d'identifiant.
            for line in self.book.log:
                line.setdefault("id", uuid4().hex[:8])
        for key, subentry in self.entry.subentries.items():
            if subentry.subentry_type != SUBENTRY_REMINDER:
                continue
            values = subentry.data
            # « Fait » remplace la dernière fois saisie, sauf si elle a été corrigée depuis.
            last = done.get(key, {})
            self._typed[key] = [values[CONF_LAST_KM], values[CONF_LAST_DATE]]
            if last.get("typed") != self._typed[key]:
                last = {}
            self.reminders[key] = Reminder(
                every_km=values.get(CONF_EVERY_KM, 0),
                every_months=int(values.get(CONF_EVERY_MONTHS, 0)),
                last_km=last.get("km", values[CONF_LAST_KM]),
                last_date=date.fromisoformat(last.get("date", values[CONF_LAST_DATE])),
                warn_km=values.get(CONF_WARN_KM, DEFAULT_WARN_KM),
                warn_days=int(values.get(CONF_WARN_DAYS, DEFAULT_WARN_DAYS)),
            )
        if self.source:
            self._read(self.hass.states.get(self.source))
        for wheel in self._tyre_sensors:
            self._read_tyre(wheel)
        watched = [item for item in (self.source, self.battery_sensor, self.tracker) if item]
        for sensors in self._tyre_sensors.values():
            watched += [item for item in sensors.values() if item not in watched]
        self.entry.async_on_unload(
            async_track_state_change_event(self.hass, watched, self._on_change)
        )
        # Les échéances à la date changent à minuit.
        self.entry.async_on_unload(
            async_track_time_change(self.hass, self._on_midnight, hour=0, minute=0, second=10)
        )

    async def async_stop(self) -> None:
        """Enregistre avant un arrêt."""
        await self._store.async_save(self._dump())

    def _dump(self) -> dict[str, Any]:
        done = {}
        for key, reminder in self.reminders.items():
            done[key] = {
                "km": reminder.last_km,
                "date": reminder.last_date.isoformat(),
                "typed": self._typed[key],
            }
        return self.book.dump() | {
            "done": done,
            "source": self.source,
            "tyres": {wheel: asdict(tyre) for wheel, tyre in self.tyres.items()},
        }

    def _siblings(self, sensor: str) -> dict[str, str]:
        """Température et pile du capteur de pression, trouvées sur le même appareil."""
        registry = er.async_get(self.hass)
        entity = registry.async_get(sensor)
        if entity is None or entity.device_id is None:
            return {}
        found = {}
        for item in er.async_entries_for_device(registry, entity.device_id):
            kind = item.device_class or item.original_device_class
            if item.domain == "sensor" and kind in ("temperature", "battery"):
                found.setdefault(kind, item.entity_id)
        return found

    @callback
    def _read_tyre(self, wheel: str) -> bool:
        """Relit une roue. Un capteur endormi ou hors de portée n'efface pas la dernière mesure."""
        sensors = self._tyre_sensors[wheel]
        states = {kind: self.hass.states.get(item) for kind, item in sensors.items()}
        source = states["pressure"]
        pressure = converted(source, PressureConverter, UnitOfPressure.BAR)
        if source is None or pressure is None or not 0 <= pressure <= MAX_PRESSURE:
            return False
        times = [state.last_updated for state in states.values() if number(state) is not None]
        return self.tyres[wheel].read(
            pressure,
            dt_util.as_local(max(times)),
            converted(states.get("temperature"), TemperatureConverter, UnitOfTemperature.CELSIUS),
            number(states.get("battery")),
        )

    @callback
    def set_tyre(
        self, wheel: str, pressure: float, temperature: float | None, battery: float | None
    ) -> None:
        """Mesure envoyée par l'appli ou relevée au manomètre."""
        shown = self.has_tyre(wheel)
        self.tyres[wheel].read(pressure, dt_util.now(), temperature, battery)
        self.changed()
        if not shown:
            # Première mesure de cette roue : ses entités n'existent pas encore.
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    def has_tyre(self, wheel: str) -> bool:
        """Cette roue a un capteur, une pression visée ou une mesure."""
        return bool(
            wheel in self._tyre_sensors
            or self.targets[wheel]
            or self.tyres[wheel].pressure is not None
        )

    def tyre_status(self, wheel: str) -> TyreStatus | None:
        """État d'un pneu."""
        return self.tyres[wheel].status(self.targets[wheel])

    @property
    def bad_tyres(self) -> dict[str, str]:
        """Pneus à regarder."""
        states = {wheel: self.tyre_status(wheel) for wheel in WHEELS}
        return {
            wheel: state.value
            for wheel, state in states.items()
            if state not in (None, TyreStatus.OK)
        }

    @callback
    def _read(self, state: State | None) -> None:
        value = number(state)
        if state is None or value is None:
            return
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfLength.KILOMETERS)
        if unit != UnitOfLength.KILOMETERS and unit in DistanceConverter.VALID_UNITS:
            value = DistanceConverter.convert(value, unit, UnitOfLength.KILOMETERS)
        self.book.read_source(value, self.today)

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        if event.data["entity_id"] == self.source:
            self._read(event.data["new_state"])
        moved = False
        for wheel, sensors in self._tyre_sensors.items():
            if event.data["entity_id"] in sensors.values():
                moved = self._read_tyre(wheel) or moved
        others = (self.source, self.battery_sensor, self.tracker)
        if event.data["entity_id"] not in others and not moved:
            return
        if event.data["entity_id"] == self.tracker and self.tracker != self.source:
            # La position ne change rien au carnet : inutile de l'enregistrer.
            self._notify()
            return
        self.changed()

    @callback
    def _on_midnight(self, now: datetime) -> None:
        self.changed()

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Abonne une entité ; renvoie la fonction de désabonnement."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def changed(self) -> None:
        """Enregistre et prévient les entités."""
        self._store.async_delay_save(self._dump, 10)
        self._notify()

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def mark_done(self, key: str) -> None:
        """Entretien fait aujourd'hui, au kilométrage actuel."""
        reminder = self.reminders[key]
        # Une échéance à la date (assurance) renouvelée en avance garde son anniversaire.
        due = reminder.due_date
        early = not reminder.every_km and due is not None and 0 <= (due - self.today).days <= 90
        reminder.last_date = due if early and due else self.today
        reminder.last_km = self.book.odometer
        self.book.note(self.today, "service", self.entry.subentries[key].title, 0)
        self.changed()

    @property
    def battery(self) -> float | None:
        """Charge du deux-roues."""
        return number(self.hass.states.get(self.battery_sensor)) if self.battery_sensor else None

    @property
    def range_km(self) -> float | None:
        """Autonomie estimée : la charge, rapportée à la distance d'une batterie pleine."""
        battery = self.battery
        if battery is None or not self.full_range:
            return None
        return round(self.full_range * max(0, min(100, battery)) / 100)

    @property
    def location(self) -> str | None:
        """Zone où se trouve le deux-roues, d'après son traceur."""
        state = self.hass.states.get(self.tracker) if self.tracker else None
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return state.state

    def status(self, key: str) -> Status:
        """État d'une échéance."""
        return self.reminders[key].status(self.book.odometer, self.today)

    def expected(self, key: str) -> date | None:
        """Date probable d'une échéance."""
        return self.reminders[key].expected(
            self.book.odometer, self.today, self.book.per_day(self.today)
        )

    @property
    def next_reminder(self) -> str | None:
        """Échéance la plus proche."""
        order = [Status.OVERDUE, Status.SOON, Status.OK]
        return min(
            self.reminders,
            key=lambda key: (
                order.index(self.status(key)),
                self.expected(key) or date.max,
                -self.reminders[key].wear(self.book.odometer, self.today),
            ),
            default=None,
        )

    @property
    def to_do(self) -> list[str]:
        """Noms des échéances proches ou dépassées."""
        return [
            self.entry.subentries[key].title
            for key in self.reminders
            if self.status(key) is not Status.OK
        ]

    def summary(self) -> dict[str, Any]:
        """Tout le carnet en une fois, pour l'appli et les automatisations."""
        today, book = self.today, self.book
        reminders = []
        for key, item in self.reminders.items():
            expected = self.expected(key)
            reminders.append(
                {
                    "id": key,
                    "name": self.entry.subentries[key].title,
                    "status": self.status(key).value,
                    "remaining_km": item.remaining_km(book.odometer),
                    "remaining_days": item.remaining_days(today),
                    "expected_date": expected.isoformat() if expected else None,
                    "wear": item.wear(book.odometer, today),
                }
            )
        reminders.sort(key=lambda item: item["wear"], reverse=True)
        tyres = {}
        for wheel, tyre in self.tyres.items():
            if not self.has_tyre(wheel):
                continue
            state = self.tyre_status(wheel)
            tyres[wheel] = {
                "pressure": tyre.pressure,
                "target": self.targets[wheel],
                "status": state.value if state else None,
                "temperature": tyre.temperature,
                "battery": tyre.battery,
                "measured_at": tyre.measured,
                "loss_per_week": tyre.loss_per_week,
            }
        position = self.hass.states.get(self.tracker) if self.tracker else None
        place = position.attributes if position else {}
        return {
            "name": self.entry.title,
            "kind": self.entry.options.get("kind"),
            "odometer": round(book.odometer, 1),
            "month_km": book.month_km(today),
            "year_km": book.year_km(today),
            "daily_average": book.per_day(today),
            "months": book.months(today),
            "year_cost": book.year_cost(today),
            "cost_per_km": book.cost_per_km(today),
            "currency": self.hass.config.currency,
            "battery": self.battery,
            "range_km": self.range_km,
            "location": self.location,
            "latitude": place.get("latitude"),
            "longitude": place.get("longitude"),
            "tyres": tyres,
            "reminders": reminders,
            "log": book.log,
        }
