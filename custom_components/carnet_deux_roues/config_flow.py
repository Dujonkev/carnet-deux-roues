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
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_BATTERY,
    CONF_EVERY_KM,
    CONF_EVERY_MONTHS,
    CONF_FRONT_SENSOR,
    CONF_FRONT_TARGET,
    CONF_FULL_RANGE,
    CONF_KIND,
    CONF_LAST_DATE,
    CONF_LAST_KM,
    CONF_ODOMETER,
    CONF_PHOTO,
    CONF_REAR_SENSOR,
    CONF_REAR_TARGET,
    CONF_REMOVE_PHOTO,
    CONF_SOURCE,
    CONF_TRACKER,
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
from .photo import BadPhoto, async_delete_photo, async_save_photo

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


def _number(high: float, unit: str, step: float = 1) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=high,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


KIND = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[KIND_ELECTRIC, KIND_FUEL, KIND_BIKE], translation_key="kind"
    )
)
TYRE_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="pressure")
)
SOURCES: dict[vol.Marker, Any] = {
    vol.Optional(CONF_SOURCE): selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="distance")
    ),
    vol.Optional(CONF_BATTERY): selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="battery")
    ),
    vol.Optional(CONF_FULL_RANGE): _number(1000, "km"),
    vol.Optional(CONF_FRONT_SENSOR): TYRE_SENSOR,
    vol.Optional(CONF_FRONT_TARGET): _number(10, "bar", 0.05),
    vol.Optional(CONF_REAR_SENSOR): TYRE_SENSOR,
    vol.Optional(CONF_REAR_TARGET): _number(10, "bar", 0.05),
    vol.Optional(CONF_TRACKER): selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["person", "device_tracker"])
    ),
    vol.Optional(CONF_PHOTO): selector.FileSelector(
        selector.FileSelectorConfig(accept="image/jpeg,image/png,image/webp")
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


async def _keep_photo(hass: HomeAssistant, values: dict[str, Any]) -> dict[str, str]:
    """Remplace l'envoi par la photo enregistrée, ou renvoie l'erreur à afficher."""
    try:
        values[CONF_PHOTO] = await async_save_photo(hass, values.pop(CONF_PHOTO))
    except (BadPhoto, ValueError):
        return {CONF_PHOTO: "bad_photo"}
    return {}


class CarnetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajout d'un deux-roues."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nom, compteur et capteurs ; les échéances habituelles sont créées d'office."""
        errors: dict[str, str] = {}
        if user_input is not None and CONF_PHOTO in user_input:
            errors = await _keep_photo(self.hass, user_input)
        if user_input is not None and not errors:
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
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_NAME, default="Scooter"): selector.TextSelector(),
                        vol.Required(CONF_KIND, default=KIND_ELECTRIC): KIND,
                        vol.Required(CONF_ODOMETER, default=0): _number(999999, "km"),
                        **SOURCES,
                    }
                ),
                user_input,
            ),
            errors=errors,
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
        old = self.config_entry.options.get(CONF_PHOTO)
        errors: dict[str, str] = {}
        if user_input is not None:
            remove = user_input.pop(CONF_REMOVE_PHOTO, False)
            if CONF_PHOTO in user_input:
                errors = await _keep_photo(self.hass, user_input)
            elif old and not remove:
                user_input[CONF_PHOTO] = old
            if not errors:
                if user_input.get(CONF_PHOTO) != old:
                    await async_delete_photo(self.hass, old)
                return self.async_create_entry(data=user_input)
        fields: dict[vol.Marker, Any] = {vol.Required(CONF_KIND): KIND, **SOURCES}
        if old:
            fields[vol.Optional(CONF_REMOVE_PHOTO, default=False)] = selector.BooleanSelector()
        shown = dict(user_input or self.config_entry.options)
        shown.pop(CONF_PHOTO, None)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), shown),
            errors=errors,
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
