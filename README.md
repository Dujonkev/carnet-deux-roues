<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="custom_components/carnet_deux_roues/brand/dark_logo@2x.png"><img src="custom_components/carnet_deux_roues/brand/logo@2x.png" alt="Carnet deux-roues" width="340"></picture></p>

<h1 align="center">🛵 Carnet deux-roues pour Home Assistant</h1>

<p align="center"><b>Kilomètres, entretien, assurance et dépenses de ton scooter, ta moto, ton vélo ou ta trottinette.</b></p>

<p align="center">
  <a href="https://github.com/Dujonkev/carnet-deux-roues/releases"><img src="https://img.shields.io/github/v/release/Dujonkev/carnet-deux-roues?label=version&color=0b5fa5" alt="Dernière version"></a>
  <a href="https://github.com/Dujonkev/carnet-deux-roues/actions/workflows/validate.yaml"><img src="https://github.com/Dujonkev/carnet-deux-roues/actions/workflows/validate.yaml/badge.svg" alt="Validation"></a>
  <a href="https://dujonkev.github.io/mr-django-domotic/carnet-deux-roues.html"><img src="https://img.shields.io/badge/tuto-pas%20%C3%A0%20pas-FFD21F" alt="Tuto pas à pas"></a>
  <a href="https://forum.hacf.fr/t/86986"><img src="https://img.shields.io/badge/forum-HACF-18BCF2" alt="Sujet sur le forum HACF"></a>
  <a href="https://buymeacoffee.com/mrdjango"><img src="https://img.shields.io/badge/M'offrir%20un%20caf%C3%A9-FF813F?logo=buymeacoffee&logoColor=white" alt="M'offrir un café"></a>
</p>

<p align="center"><img src="docs/illustration.jpg" alt="Illustration de Carnet deux-roues" width="820"></p>

<p align="center"><i>English summary at the <a href="#-english">end of this page</a>.</i></p>

Tu sais quand tu as changé tes pneus ? Le carnet, oui. Il fait avancer le compteur avec un capteur de distance, calcule ce qu'il reste avant chaque entretien, et te donne une date probable selon ton rythme.

100 % local, sans compte ni abonnement.

## 🚀 Installation

1. **Paramètres → Marketplace → Ajouter grâce à un lien** → colle `https://github.com/Dujonkev/carnet-deux-roues` → **Ajouter**.
2. Installe **Carnet deux-roues**, puis redémarre Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → Carnet deux-roues**.

Prérequis : Home Assistant **2025.7** ou plus récent. Installation manuelle possible : copie `custom_components/carnet_deux_roues` dans `/config/custom_components/`.

Ajoute-la une fois par deux-roues. Donne son nom, son type et son **kilométrage actuel**.

> ⚠️ Révision, pneus, freins, vidange et assurance sont créés d'office avec des **valeurs de départ**. Elles ne viennent pas d'un constructeur : remplace-les par celles du manuel de ton deux-roues, et indique la dernière fois que chaque entretien a été fait.

## 🔢 Un compteur qui avance tout seul

Choisis un **capteur de distance** (facultatif) : [Ma tournée](https://github.com/Dujonkev/ma-tournee), un traceur GPS, un compteur connecté… Un total comme un compteur du jour qui repart à zéro marchent tous les deux. Un bond de plus de 300 km entre deux relevés est ignoré, car c'est une erreur du capteur.

Sans capteur, relève ton compteur de temps en temps dans **Relevé du compteur**. Fais-le aussi avec un capteur : un traceur GPS dérive un peu.

## 🔧 Les échéances

Chaque échéance dépend des **kilomètres**, de la **date**, ou des deux : la première limite atteinte compte. Ajoute les tiennes (contrôle technique, chaîne, batterie…) avec **Ajouter une échéance**.

| État | Quand (réglages d'origine) |
| --- | --- |
| **À jour** | Il reste plus de 300 km et plus de 30 jours |
| **À prévoir** | 300 km ou 30 jours, ou moins |
| **Dépassé** | La limite est passée |

Le bouton **Fait** repart d'aujourd'hui et du kilométrage actuel. Pour une échéance à la date seule, comme l'assurance, la renouveler jusqu'à 90 jours en avance garde la date anniversaire.

## 🧩 Entités

| Entité | Rôle |
| --- | --- |
| `sensor` **Kilométrage** et `number` **Relevé du compteur** | Le compteur, et de quoi le corriger |
| `sensor` **Kilomètres ce mois-ci**, **Moyenne par jour** | Moyenne sur 30 jours, après une semaine de recul |
| `sensor` **Prochaine échéance** | La plus proche, avec ce qu'il reste en attributs |
| `sensor` par **échéance** | L'état, avec `remaining_km`, `remaining_days`, `expected_date`, `wear` |
| `button` **… : fait** | Un par échéance |
| `binary_sensor` **Entretien à prévoir** | Allumé dès qu'une échéance approche |
| `sensor` **Dépenses de l'année** | Le total, avec les 20 dernières lignes du journal |
| `sensor` **Batterie** | Si tu as choisi un capteur |

## 📋 Carte fournie

| Thème clair | Thème sombre |
| :---: | :---: |
| <img src="docs/carte.png" alt="Carte Carnet deux-roues, thème clair" width="300"> | <img src="docs/carte-nuit.png" alt="Carte Carnet deux-roues, thème sombre" width="300"> |

Elle est chargée automatiquement. Sur ton tableau de bord : **Modifier → Ajouter une carte**, puis cherche « Carnet deux-roues ». En YAML :

```yaml
type: custom:carnet-deux-roues-card
```

Avec plusieurs deux-roues, choisis le bon dans l'éditeur de la carte.

## 💶 Noter une dépense

Depuis la carte, ou dans une automatisation :

```yaml
action: carnet_deux_roues.add_note
data:
  device_id: ton_deux_roues
  text: Pneu arrière
  kind: repair # repair, energy, gear ou other
  cost: 62.90
```

## 🔔 Être prévenu

Importe le blueprint [`rappel_entretien.yaml`](blueprints/automation/carnet_deux_roues/rappel_entretien.yaml) (**Paramètres → Automatisations → Blueprints → Importer**), choisis tes échéances, puis l'action :

```yaml
action: notify.notify
data:
  title: "{{ titre }}"
  message: "{{ message }}"
```

## ❓ En cas de souci

- **Le compteur n'avance pas** : le premier relevé du capteur sert de point de départ, seuls les suivants comptent. Vérifie aussi que c'est bien un cumul, pas une distance à la maison.
- **La date probable manque** : il faut une semaine de trajets.
- **Autre chose** : ouvre une [issue](https://github.com/Dujonkev/carnet-deux-roues/issues) avec les diagnostics. Ils ne contiennent pas ton journal de dépenses.

Le carnet est un pense-bête : il ne remplace ni le manuel, ni un contrôle des freins et des pneus.

## 🇬🇧 English

A logbook for your scooter, motorbike, bicycle or kick scooter. The odometer can follow any distance sensor (total or daily counter). Reminders depend on distance, date, or both, with an expected date based on your riding pace, and a Done button. Default intervals are only starting points: check your vehicle's manual. Expenses, a dashboard card and a reminder blueprint are included. Fully local, configured from the UI, English and French.

## Licence

[MIT](LICENSE). Projet personnel. L'illustration en haut de page a été créée avec Gemini ; les aperçus de la carte sont de vraies captures, avec des prénoms et des valeurs d'exemple.
