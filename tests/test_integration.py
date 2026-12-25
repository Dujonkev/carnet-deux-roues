"""L'intégration dans Home Assistant."""

from contextlib import nullcontext
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from PIL import Image
import pytest
import voluptuous as vol

from custom_components.carnet_deux_roues.const import DOMAIN
from custom_components.carnet_deux_roues.diagnostics import async_get_config_entry_diagnostics
from custom_components.carnet_deux_roues.photo import photo_path

SOURCE = "sensor.distance"
UPLOAD = "3f2b8c1e5d4a4f6b9a7c0e1d2f3a4b5c"


@pytest.fixture
async def entry(hass: HomeAssistant, freezer):
    """Un scooter électrique à 10 000 km."""
    freezer.move_to("2026-12-25 12:00:00+00:00")
    hass.config.language = "fr"
    hass.states.async_set(SOURCE, "100", {"unit_of_measurement": "km"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "VS1", "kind": "electric", "odometer": 10000, "distance_sensor": SOURCE},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0]


def _id(hass, entry, title, key):
    sub = next(s for s in entry.subentries.values() if s.title == title)
    domain = "button" if key == "done" else "sensor"
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{sub.subentry_id}_{key}")


async def test_ride_until_service(hass: HomeAssistant, entry) -> None:
    """Le compteur avance, la révision approche, « Fait » la remet à zéro."""
    service = _id(hass, entry, "Révision", "reminder")
    assert hass.states.get(service).state == "ok"
    value = 100
    for _ in range(19):
        value += 250
        hass.states.async_set(SOURCE, str(value), {"unit_of_measurement": "km"})
        await hass.async_block_till_done()
    state = hass.states.get(service)
    assert state.state == "soon"
    assert state.attributes["remaining_km"] == 250
    assert float(hass.states.get("sensor.vs1_kilometrage").state) == 14750
    assert hass.states.get("binary_sensor.vs1_entretien_a_prevoir").state == "on"

    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, entry, "Révision", "done")}, blocking=True
    )
    assert hass.states.get(service).state == "ok"
    assert hass.states.get(service).attributes["due_km"] == 19750

    # Tout est gardé après un rechargement.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(service).attributes["due_km"] == 19750
    assert float(hass.states.get("sensor.vs1_kilometrage").state) == 14750


async def test_insurance_renewed_early_keeps_its_day(hass: HomeAssistant, entry, freezer) -> None:
    """Payer l'assurance deux semaines avant ne raccourcit pas l'année."""
    freezer.move_to("2027-12-11 12:00:00+00:00")
    insurance = _id(hass, entry, "Assurance", "reminder")
    await hass.services.async_call(
        "button", "press", {"entity_id": _id(hass, entry, "Assurance", "done")}, blocking=True
    )
    assert str(hass.states.get(insurance).attributes["due_date"]) == "2028-12-25"


async def test_note(hass: HomeAssistant, entry) -> None:
    """Une dépense va dans le journal ; un mauvais appareil est refusé."""
    device = er.async_get(hass).async_get("sensor.vs1_kilometrage").device_id
    await hass.services.async_call(
        DOMAIN, "add_note", {"device_id": device, "text": "Pneu", "cost": 62.9}, blocking=True
    )
    state = hass.states.get("sensor.vs1_depenses_de_l_annee")
    assert float(state.state) == 62.9
    assert state.attributes["log"][0]["km"] == 10000
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "add_note", {"device_id": "x", "text": "Pneu"}, blocking=True
        )


async def test_edit_reminder(hass: HomeAssistant, entry) -> None:
    """Il faut un intervalle ; une dernière fois corrigée remplace « Fait »."""
    sub = next(s for s in entry.subentries.values() if s.title == "Pneus")
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "reminder"),
        context={"source": "reconfigure", "subentry_id": sub.subentry_id},
    )
    form = {
        "name": "Pneus",
        "every_km": 0,
        "every_months": 0,
        "last_km": 9000,
        "last_date": "2026-06-01",
        "warn_km": 300,
        "warn_days": 30,
    }
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], form)
    assert result["errors"] == {"base": "no_interval"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], form | {"every_km": 8000}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    state = hass.states.get(_id(hass, entry, "Pneus", "reminder"))
    assert state.attributes["remaining_km"] == 7000


async def test_number_options_diagnostics(hass: HomeAssistant, entry) -> None:
    """Relevé du compteur, réglages, diagnostics, arrêt."""
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.vs1_releve_du_compteur", "value": 10120}, True
    )
    assert float(hass.states.get("sensor.vs1_kilometres_ce_mois_ci").state) == 120
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["book"]["log"] == 0
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"kind": "electric"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_deleted_reminder_disappears(hass: HomeAssistant, entry) -> None:
    """Supprimer une échéance retire son capteur et son bouton, pas les autres."""
    tyres = next(s for s in entry.subentries.values() if s.title == "Pneus")
    sensor, button = _id(hass, entry, "Pneus", "reminder"), _id(hass, entry, "Pneus", "done")
    assert sensor and button
    hass.config_entries.async_remove_subentry(entry, tyres.subentry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert registry.async_get(sensor) is None
    assert registry.async_get(button) is None
    assert hass.states.get(_id(hass, entry, "Freins", "reminder")).state == "ok"


def _upload(path):
    """Imite un fichier envoyé depuis l'interface."""
    return patch(
        "custom_components.carnet_deux_roues.photo.process_uploaded_file",
        return_value=nullcontext(path),
    )


async def _options(hass, entry, values):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    return result


async def test_photo(hass: HomeAssistant, entry, tmp_path) -> None:
    """La photo est réduite, perd son lieu, se remplace, se garde et se retire."""
    hass.config.config_dir = str(tmp_path)
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (43.0, 33.0, 0.0)}
    source = tmp_path / "scooter.jpg"
    Image.new("RGB", (4000, 3000), "white").save(source, exif=exif)
    with _upload(source):
        result = await _options(hass, entry, {"kind": "electric", "photo": UPLOAD})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    first = photo_path(hass, entry.options["photo"])
    with Image.open(first) as saved:
        assert saved.size == (1280, 960)
        assert not saved.getexif()
    image = hass.data["entity_components"]["image"].get_entity("image.vs1_photo")
    assert await image.async_image() == first.read_bytes()

    # Sans nouvel envoi, la photo reste.
    await _options(hass, entry, {"kind": "electric"})
    assert entry.options["photo"] == first.name

    # Un fichier illisible ne remplace rien.
    bad = tmp_path / "bad.jpg"
    bad.write_text("pas une image")
    with _upload(bad):
        result = await _options(hass, entry, {"kind": "electric", "photo": UPLOAD})
    assert result["errors"] == {"photo": "bad_photo"}
    assert first.exists()

    with _upload(source):
        await _options(hass, entry, {"kind": "electric", "photo": UPLOAD})
    second = photo_path(hass, entry.options["photo"])
    assert second.exists() and not first.exists()

    await _options(hass, entry, {"kind": "electric", "remove_photo": True})
    assert "photo" not in entry.options
    assert not second.exists()
    assert hass.states.get("image.vs1_photo") is None


async def test_tracker(hass: HomeAssistant, entry) -> None:
    """La position suit le traceur choisi."""
    assert hass.states.get("sensor.vs1_position") is None
    hass.states.async_set("person.scooter", "home", {"latitude": 43.5, "longitude": 7.0})
    await _options(hass, entry, {"kind": "electric", "tracker": "person.scooter"})
    state = hass.states.get("sensor.vs1_position")
    assert state.state == "home"
    assert state.attributes["tracker"] == "person.scooter"
    assert "latitude" not in state.attributes
    hass.states.async_set("person.scooter", "Cosmo", {"latitude": 43.6, "longitude": 7.0})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.vs1_position").state == "Cosmo"
    hass.states.async_set("person.scooter", "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.vs1_position").state == "unknown"


async def test_add_distance(hass: HomeAssistant, entry) -> None:
    """L'action avance le compteur, sauf si un capteur s'en charge déjà."""
    device = er.async_get(hass).async_get("sensor.vs1_kilometrage").device_id

    async def ride(distance):
        await hass.services.async_call(
            DOMAIN, "add_distance", {"device_id": device, "distance": distance}, blocking=True
        )

    await ride(4.2)
    assert float(hass.states.get("sensor.vs1_kilometrage").state) == 10000
    await _options(hass, entry, {"kind": "electric"})
    await ride(4.2)
    assert float(hass.states.get("sensor.vs1_kilometrage").state) == 10004.2
    assert float(hass.states.get("sensor.vs1_kilometres_ce_mois_ci").state) == 4.2
    with pytest.raises(vol.Invalid):
        await ride(5000)
