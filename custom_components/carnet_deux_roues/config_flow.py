"""Configuration depuis l'interface : un deux-roues, puis ses échéances."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_BATTERY,
    CONF_EVERY_KM,
    CONF_EVERY_MONTHS,
    CONF_KIND,
    CONF_LAST_DATE,
    CONF_LAST_KM,
    CONF_ODOMETER,
    CONF_SOURCE,
    CONF_WARN_DAYS,
    CONF_WARN_KM,
    DEFAULT_WARN_DAYS,
    DEFAULT_WARN_KM,
    DOMAIN,
    KIND_BIKE,
    KIND_ELECTRIC,
    KIND_FUEL,
    SUBENTRY_REMINDER,
)

# Valeurs de départ (km, mois), à remplacer par celles du manuel.
PRESETS: dict[str, tuple[tuple[str, str, int, int], ...]] = {
    KIND_ELECTRIC: (
        ("Révision", "Service", 5000, 12),
        ("Pneus", "Tyres", 8000, 0),
        ("Freins", "Brakes", 5000, 0),
        ("Assurance", "Insurance", 0, 12),
    ),
    KIND_FUEL: (
        ("Révision", "Service", 5000, 12),
        ("Vidange", "Oil change", 3000, 12),
        ("Pneus", "Tyres", 8000, 0),
        ("Freins", "Brakes", 5000, 0),
        ("Assurance", "Insurance", 0, 12),
    ),
    KIND_BIKE: (
        ("Pneus", "Tyres", 3000, 0),
        ("Freins", "Brakes", 1500, 0),
        ("Assurance", "Insurance", 0, 12),
    ),
}


def _number(high: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0, max=high, step=1, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX
        )
    )


KIND = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[KIND_ELECTRIC, KIND_FUEL, KIND_BIKE], translation_key="kind"
    )
)
SOURCES: dict[vol.Marker, Any] = {
    vol.Optional(CONF_SOURCE): selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="distance")
    ),
    vol.Optional(CONF_BATTERY): selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="battery")
    ),
}
REMINDER_FIELDS: dict[vol.Marker, Any] = {
    vol.Required(CONF_NAME): selector.TextSelector(),
    vol.Required(CONF_EVERY_KM, default=0): _number(100000, "km"),
    vol.Required(CONF_EVERY_MONTHS, default=0): _number(120, "mois"),
    vol.Required(CONF_LAST_KM): _number(999999, "km"),
    vol.Required(CONF_LAST_DATE): selector.DateSelector(),
    vol.Required(CONF_WARN_KM, default=DEFAULT_WARN_KM): _number(5000, "km"),
    vol.Required(CONF_WARN_DAYS, default=DEFAULT_WARN_DAYS): _number(180, "j"),
}


class CarnetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajout d'un deux-roues."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nom, compteur et capteurs ; les échéances habituelles sont créées d'office."""
        if user_input is not None:
            odometer = user_input.pop(CONF_ODOMETER)
            name = user_input.pop(CONF_NAME)
            french = self.hass.config.language.startswith("fr")
            subentries: list[ConfigSubentryData] = [
                {
                    "data": {
                        CONF_EVERY_KM: km,
                        CONF_EVERY_MONTHS: months,
                        CONF_LAST_KM: odometer,
                        CONF_LAST_DATE: dt_util.now().date().isoformat(),
                        CONF_WARN_KM: DEFAULT_WARN_KM,
                        CONF_WARN_DAYS: DEFAULT_WARN_DAYS,
                    },
                    "subentry_type": SUBENTRY_REMINDER,
                    "title": fr if french else en,
                    "unique_id": None,
                }
                for fr, en, km, months in PRESETS[user_input[CONF_KIND]]
            ]
            return self.async_create_entry(
                title=name,
                data={CONF_ODOMETER: odometer},
                options=user_input,
                subentries=subentries,
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default="Scooter"): selector.TextSelector(),
                    vol.Required(CONF_KIND, default=KIND_ELECTRIC): KIND,
                    vol.Required(CONF_ODOMETER, default=0): _number(999999, "km"),
                    **SOURCES,
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CarnetOptionsFlow:
        """Capteurs modifiables."""
        return CarnetOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Échéances libres."""
        return {SUBENTRY_REMINDER: ReminderFlow}


class CarnetOptionsFlow(OptionsFlow):
    """Change le type et les capteurs."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Un seul écran."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_KIND): KIND, **SOURCES}), self.config_entry.options
            ),
        )


class ReminderFlow(ConfigSubentryFlow):
    """Ajoute ou modifie une échéance."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Nouvelle échéance."""
        return await self._form("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Échéance existante."""
        return await self._form("reconfigure", user_input)

    async def _form(self, step: str, user_input: dict[str, Any] | None) -> SubentryFlowResult:
        errors = {}
        if user_input is not None:
            if user_input[CONF_EVERY_KM] or user_input[CONF_EVERY_MONTHS]:
                values = dict(user_input)
                name = values.pop(CONF_NAME)
                if step == "user":
                    return self.async_create_entry(title=name, data=values)
                return self.async_update_and_abort(
                    self._get_entry(), self._get_reconfigure_subentry(), title=name, data=values
                )
            errors["base"] = "no_interval"
        entry = self._get_entry()
        vehicle = getattr(entry, "runtime_data", None)
        current: dict[str, Any] = {
            CONF_LAST_KM: round(vehicle.book.odometer) if vehicle else 0,
            CONF_LAST_DATE: dt_util.now().date().isoformat(),
        }
        if step == "reconfigure":
            subentry = self._get_reconfigure_subentry()
            current = {CONF_NAME: subentry.title, **subentry.data}
            # Le bouton « Fait » a pu avancer la dernière fois : on montre la vraie.
            if vehicle and (reminder := vehicle.reminders.get(subentry.subentry_id)):
                current[CONF_LAST_KM] = round(reminder.last_km)
                current[CONF_LAST_DATE] = reminder.last_date.isoformat()
        return self.async_show_form(
            step_id=step,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(REMINDER_FIELDS), user_input or current
            ),
            errors=errors,
        )
