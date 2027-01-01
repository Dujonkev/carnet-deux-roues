# Journal des versions

## 1.3.2 — application Android 1.0.1

- **Application Android 1.0.1** : exécution thread-safe des retours BLE TPMS sur le thread principal (`TpmsScanner`) et vérification du jeton déchiffré dans `Api.configured()`.

## 1.3.1

- **Compatibilité Home Assistant 2027.1** : les actions (`add_distance`, `add_note`, `mark_done`, `set_odometer`, `set_tyre`, `get_vehicles`) et l'API de l'appli n'utilisent plus `device_registry.async_get_device` ni `DeviceEntry.config_entries`, dépréciés. Elles échouaient avec une erreur sur Home Assistant 2027.1.

## 1.3.0 (26 décembre 2026)

- **Pression des pneus** avec un capteur TPMS : dernière mesure gardée quand le capteur dort, alerte trop bas ou trop haut, détection d'une fuite lente malgré le froid
- **Application Android** : carnet complet, lecture des capteurs TPMSII par Bluetooth, export CSV et deux widgets
- Nouveaux capteurs : kilomètres de l'année, coût au kilomètre, autonomie estimée, pneus à vérifier
- Carte : pneus, kilomètres par mois, et une dépense notée par erreur s'efface
- Blueprint « Alerte pneus »
- Nouvelles actions : `set_tyre_pressure`, `set_odometer`, `mark_done`, `remove_note`, `get_vehicles`

## 1.2.0 (25 décembre 2026)

- Fonctionne avec Ma tournée (1.10 ou plus récente) : choisis le scooter dans Ma tournée, ses kilomètres vont dans le bon carnet
- Nouvelle action `carnet_deux_roues.add_distance`

## 1.1.0 (25 décembre 2026)

- Photo du deux-roues, réduite et sans position GPS, ou image du traceur
- Traceur : position, plan avec le trajet des dernières 24 heures, bouton « Y aller » (Google Maps ou Waze)
- Nouveaux réglages de la carte : afficher le plan, choix de l'itinéraire

## 1.0.0 (25 décembre 2026)

Première version.

- Compteur automatique avec un capteur de distance, total ou journalier
- Échéances au kilomètre, à la date, ou les deux, avec date probable et bouton « Fait »
- Dépenses et journal, depuis la carte ou une automatisation
- Carte de tableau de bord, en thème clair ou sombre
- Blueprint « Rappel d'entretien »
