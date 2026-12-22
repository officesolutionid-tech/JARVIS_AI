#!/usr/bin/env bash
# Pasang dependensi JARVIS AI di Termux (Android).
#
# Pemakaian:
#   bash install-termux.sh              # inti: Python + Termux:API
#   bash install-termux.sh --vision     # + Pillow untuk analisis gambar server
#   bash install-termux.sh --cli        # + Node.js untuk CLI tools/jarvis.ts
#   bash install-termux.sh --all        # semuanya
set -euo pipefail

MODE="${1:-dasar}"
VISION=0
CLI=0
case "${MODE}" in
	dasar|--dasar) ;;
	--vision) VISION=1 ;;
	--cli) CLI=1 ;;
	--all|--semua) VISION=1; CLI=1 ;;
	*)
		echo "Pemakaian: bash install-termux.sh [--vision|--cli|--all]"
		exit 1
		;;
esac

if ! command -v pkg >/dev/null 2>&1; then
	echo "⚠️  Script ini untuk Termux (perintah 'pkg' tidak ditemukan)."
	echo "Untuk Linux biasa: pastikan python3 tersedia, lalu jalankan ./run.sh"
	exit 1
fi

echo "📦 Memperbarui daftar paket Termux…"
pkg update -y >/dev/null || true

echo "📦 Memasang Python + Termux:API…"
pkg install -y python termux-api

if [[ ${VISION} -eq 1 ]]; then
	echo "🖼️  Memasang dependensi vision (Pillow)…"
	pkg install -y libjpeg-turbo libpng zlib python-pip || true
	python -m pip install --upgrade pip >/dev/null 2>&1 || true
	python -m pip install pillow || {
		echo "⚠️  Pillow gagal dipasang. JARVIS tetap berjalan tanpa analisis gambar server."
		echo "    Coba: pkg install libjpeg-turbo && pip install pillow"
	}
fi

if [[ ${CLI} -eq 1 ]]; then
	echo "📦 Memasang Node.js untuk CLI TypeScript…"
	pkg install -y nodejs-lts || pkg install -y nodejs
	node --version || true
fi

echo
echo "✅ Selesai. Cara menjalankan:"
echo "   cd $(cd "$(dirname "$0")" && pwd)"
echo "   chmod +x run.sh"
echo "   ./run.sh"
echo
echo "Opsional:"
echo "   termux-setup-storage      # akses penyimpanan (untuk simpan/impor berkas)"
echo "   ./run.sh 8790             # ganti port"
echo "   node tools/jarvis.ts status   # CLI (jika memasang --cli)"
echo "   Ollama lokal: pasang Ollama, lalu 'ollama pull qwen2.5:3b' dan atur ai.mode=ollama di Pengaturan."
