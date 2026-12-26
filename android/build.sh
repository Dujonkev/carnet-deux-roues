#!/usr/bin/env bash
# Compile l'application Android Carnet deux-roues sans Gradle : aapt2 + javac + d8 + apksigner.
# Usage : ANDROID_HOME=/chemin/vers/sdk ./build.sh
# Variables facultatives : KEYSTORE, KEYSTORE_PASSWORD (sinon une clé locale est créée).
set -euo pipefail
cd "$(dirname "$0")"

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/opt/android}}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-35/android.jar"
OUT=build
KEYSTORE="${KEYSTORE:-carnet.keystore}"
KEYSTORE_PASSWORD="${KEYSTORE_PASSWORD:-carnet-deux-roues}"
# L'appli porte le même numéro que l'intégration, donc que le tag : Obtainium compare les deux.
VERSION=$(python3 -c "import json;print(json.load(open('../custom_components/carnet_deux_roues/manifest.json'))['version'])")
if [[ ! "$VERSION" =~ ^([0-9]+)\.([0-9]{1,2})\.([0-9]{1,2})$ ]]; then
  echo "Version inattendue dans manifest.json : $VERSION" >&2
  exit 1
fi
VERSION_CODE=$((10#${BASH_REMATCH[1]} * 10000 + 10#${BASH_REMATCH[2]} * 100 + 10#${BASH_REMATCH[3]}))

rm -rf "$OUT" && mkdir -p "$OUT/res" "$OUT/gen" "$OUT/classes" "$OUT/dex"

"$BT/aapt2" compile --dir res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$JAR" --manifest AndroidManifest.xml --java "$OUT/gen" \
  --min-sdk-version 26 --target-sdk-version 35 \
  --version-name "$VERSION" --version-code "$VERSION_CODE" "$OUT/res.zip"

javac -nowarn -Xlint:-options -source 8 -target 8 -encoding UTF-8 \
  -bootclasspath "$JAR:$BT/core-lambda-stubs.jar" -classpath "$JAR" \
  -d "$OUT/classes" $(find src "$OUT/gen" -name '*.java')
"$BT/d8" --release --min-api 26 --lib "$JAR" --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')

cp "$OUT/base.apk" "$OUT/unsigned.apk"
(cd "$OUT/dex" && zip -q -j ../unsigned.apk classes.dex)
"$BT/zipalign" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"

if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -storepass "$KEYSTORE_PASSWORD" -keypass "$KEYSTORE_PASSWORD" \
    -alias carnet -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Carnet deux-roues, O=Dujonkev, C=FR" >/dev/null 2>&1
  echo "Nouvelle clé de signature créée : $KEYSTORE (garde-la : les mises à jour doivent être signées avec)."
fi
"$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass "pass:$KEYSTORE_PASSWORD" --ks-key-alias carnet \
  --out "$OUT/CarnetDeuxRoues-$VERSION.apk" "$OUT/aligned.apk"
"$BT/apksigner" verify "$OUT/CarnetDeuxRoues-$VERSION.apk"
"$BT/aapt2" dump badging "$OUT/CarnetDeuxRoues-$VERSION.apk" | grep -F "versionCode='$VERSION_CODE' versionName='$VERSION'"
echo "APK : $(pwd)/$OUT/CarnetDeuxRoues-$VERSION.apk"
