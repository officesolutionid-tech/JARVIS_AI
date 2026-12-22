#!/usr/bin/env bash
# Bangun aplikasi.apk JARVIS AI tanpa Gradle (aapt + javac + dalvik-exchange).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

cari() { command -v "$1" 2>/dev/null || true; }
AAPT="${AAPT:-$(cari aapt)}"
DX="${DX:-$(cari dx)}"
DX="${DX:-$(cari dalvik-exchange)}"
ZIPALIGN="${ZIPALIGN:-$(cari zipalign)}"
APKSIGNER="${APKSIGNER:-$(cari apksigner)}"
KEYTOOL="${KEYTOOL:-$(cari keytool)}"
JAVAC="${JAVAC:-$(cari javac)}"

ANDROID_JAR="${ANDROID_JAR:-}"
if [[ -z ${ANDROID_JAR} ]]; then
	for kandidat in \
		"${DIR}/sdk_android.jar" \
		"${DIR}/sdk/platforms/android-23/android.jar" \
		/usr/lib/android-sdk/platforms/android-23/android.jar \
		/opt/android-sdk/platforms/android-23/android.jar; do
		if [[ -f ${kandidat} ]]; then ANDROID_JAR="${kandidat}"; break; fi
	done
fi
if [[ -z ${ANDROID_JAR} ]]; then
	ANDROID_JAR="$(
		find "${DIR}/sdk" /usr/share/java \
			/usr/lib/android-sdk/platforms /opt/android-sdk/platforms \
			-maxdepth 3 -type f -name 'android*.jar' -print 2>/dev/null | head -1 || true
	)"
fi

kurang=()
[[ -n ${AAPT} ]] || kurang+=(aapt)
[[ -n ${JAVAC} ]] || kurang+=(javac)
[[ -n ${DX} ]] || kurang+=(dx/atau/dalvik-exchange)
[[ -n ${ZIPALIGN} ]] || kurang+=(zipalign)
[[ -n ${APKSIGNER} ]] || kurang+=(apksigner)
[[ -n ${KEYTOOL} ]] || kurang+=(keytool)
[[ -n ${ANDROID_JAR} ]] || kurang+=(android.jar)
if [[ ${#kurang[@]} -gt 0 ]]; then
	echo "⚠️  Tool belum ada: ${kurang[*]}"
	echo "Pasang: apt-get install -y android-sdk-build-tools android-sdk-platform-23 dalvik-exchange openjdk-17-jdk-headless"
	exit 1
fi

if [[ ! -d assets/www ]] || [[ ! -f assets/www/index.html ]]; then
	echo "⚠️  assets/www belum ada. Menyalin frontend…"
	bash siapkan-aset.sh
fi

BANGUN="build"
KEYSTORE="${KEYSTORE:-$(pwd)/jarvis.keystore}"
SANDI="${KEYSTORE_PASS:-jarvis123}"
rm -rf "${BANGUN}"
mkdir -p "${BANGUN}/gen" "${BANGUN}/classes"

echo "1/6 Mengemas manifest, resources & assets…"
"${AAPT}" package -f -m -J "${BANGUN}/gen" -M AndroidManifest.xml -S res -A assets \
	-I "${ANDROID_JAR}" -F "${BANGUN}/base.apk"

echo "2/6 Menyusun Java…"
SUMBER=()
while IFS= read -r f; do SUMBER+=("${f}"); done < <(find src "${BANGUN}/gen" -name '*.java' | sort)
"${JAVAC}" -source 8 -target 8 -nowarn -encoding UTF-8 \
	-classpath "${ANDROID_JAR}" -d "${BANGUN}/classes" "${SUMBER[@]}"

echo "3/6 Mengubah .class menjadi classes.dex…"
"${DX}" --dex --output="${BANGUN}/classes.dex" "${BANGUN}/classes"

echo "4/6 Memasukkan dex ke APK…"
(cd "${BANGUN}" && zip -q -u base.apk classes.dex)

echo "5/6 Merapikan & menandatangani…"
"${ZIPALIGN}" -f 4 "${BANGUN}/base.apk" "${BANGUN}/unsigned.apk"
if [[ ! -f ${KEYSTORE} ]]; then
	echo "    Membuat keystore baru: ${KEYSTORE}"
	"${KEYTOOL}" -genkeypair -keystore "${KEYSTORE}" -alias jarvis \
		-keyalg RSA -keysize 2048 -validity 10000 -storepass "${SANDI}" -keypass "${SANDI}" \
		-dname "CN=JARVIS AI, OU=Pribadi, O=JARVIS, L=Indonesia, C=ID" >/dev/null 2>&1
fi
"${APKSIGNER}" sign --min-sdk-version 23 \
	--ks "${KEYSTORE}" --ks-pass "pass:${SANDI}" --key-pass "pass:${SANDI}" \
	--out aplikasi.apk "${BANGUN}/unsigned.apk"

echo "6/6 Memverifikasi…"
"${APKSIGNER}" verify --min-sdk-version 23 aplikasi.apk
mkdir -p ../installer/android
cp -f aplikasi.apk ../installer/android/aplikasi.apk
ls -lh aplikasi.apk ../installer/android/aplikasi.apk
echo "✅ Selesai: android/aplikasi.apk (salinan: installer/android/aplikasi.apk)"
