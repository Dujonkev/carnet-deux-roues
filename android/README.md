# Application Android Carnet deux-roues

Petite application en Java, sans dépendance, pour l'intégration Carnet deux-roues **1.3.0 ou plus récente**.

![Accueil, pneus, entretien et journal](../docs/appli.png)

## Installation

1. Télécharge `CarnetDeuxRoues-….apk` depuis les [versions](https://github.com/Dujonkev/carnet-deux-roues/releases/latest) et ouvre-le. Android peut demander d'autoriser l'installation depuis cette source.
2. Au premier lancement, donne l'adresse **HTTPS** de Home Assistant et un jeton : **profil → Sécurité → Jetons d'accès longue durée → Créer un jeton**.

## Lire les capteurs de pression

Onglet **Pneus → Lire les capteurs**, à côté du deux-roues. La première fois, indique la roue de chaque capteur. Ensuite, ouvrir l'onglet suffit : chaque mesure est envoyée au carnet.

- Compatible avec les capteurs de l'appli **TPMSII** (« Type A » de [TPMS_BLE](https://github.com/bkbilly/tpms_ble), dont vient la description du format). Pour un autre modèle, saisis la pression.
- Un capteur endormi peut rester muet. S'il n'est pas entendu, roule quelques mètres et recommence.
- L'écoute s'arrête après une minute, ou dès que tu quittes l'appli.

## Widgets

![Mon deux-roues et Pression des pneus](../docs/appli-widgets.png)

**Réglages → Widgets de l'écran d'accueil**, ou un appui long sur l'écran d'accueil → **Widgets**. Avec plusieurs deux-roues, chaque widget peut montrer le sien. Android les actualise toutes les 30 minutes environ, moins souvent en économie de batterie. Le bouton ↻ force la mise à jour.

## Vie privée

- L'appli ne parle qu'à ton Home Assistant. Le jeton et la copie du carnet sont chiffrés sur le téléphone.
- Le Bluetooth sert seulement à écouter les capteurs, appli ouverte. Avant Android 12, Android demande la position pour cela : l'appli ne la lit pas.

Icônes : [Material Icons](https://github.com/google/material-design-icons) (licence Apache 2.0).

## Compilation

Il faut un JDK 17 ou plus récent et le SDK Android avec `platforms;android-35` et `build-tools;35.0.0`.

```bash
ANDROID_HOME=/chemin/vers/android-sdk ./build.sh
```

Au premier passage, le script crée la clé `carnet.keystore`, ignorée par Git. **Garde-la** : Android refuse une mise à jour signée avec une autre clé.

## APK joint aux versions

À chaque tag `vX.Y.Z`, GitHub compile l'APK et le joint à la version, si ces deux secrets existent (**Settings → Secrets and variables → Actions**) :

- `ANDROID_KEYSTORE_BASE64` : la clé, encodée avec `base64 -w0 carnet.keystore` ;
- `ANDROID_KEYSTORE_PASSWORD` : son mot de passe.

Sans eux, la version sort sans APK, avec un avertissement.
