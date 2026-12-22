#!/usr/bin/env bash
# Salin frontend JARVIS AI ke assets/www agar APK berjalan sepenuhnya offline.
set -euo pipefail
cd "$(dirname "$0")"

SUMBER="../app"
if [[ ! -f "${SUMBER}/index.html" ]]; then
	echo "⚠️  Frontend belum ada: ${SUMBER}/index.html"
	exit 1
fi

rm -rf assets/www
mkdir -p assets/www
cp -R "${SUMBER}/." assets/www/

# Service worker tidak dipakai di WebView (file://), tetapi tidak berbahaya.
echo "✅ Aset disalin: $(find assets/www -type f | wc -l) file ke assets/www/"
