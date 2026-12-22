# JARVIS AI — Asisten Pribadi Lokal

**JARVIS AI** adalah asisten pribadi bergaya JARVIS yang berjalan **lokal**:
chat AI hibrida, suara (dengar + bicara), computer vision lewat kamera,
dasbor HUD sci-fi, pengingat, catatan, memori, cuaca, dan kendali perangkat
rumah. Data tersimpan di perangkat Anda; tidak wajib API key.

> 📘 **Baru pertama kali?** Ikuti [Panduan Pemasangan & Penggunaan (PDF, 31 halaman)](docs/PANDUAN-INSTALL-DAN-JALANKAN.pdf)
> — ditulis langkah demi langkah untuk pemula, dari memasang Python sampai mencadangkan data.

Proyek ini dikemas dalam **tiga bentuk** yang memakai inti fitur yang sama:

| # | Bentuk | Berkas | Kebutuhan |
| --- | --- | --- | --- |
| 1 | **Web app** | `server.py` + `app/` | Python 3.10+ (stdlib saja) |
| 2 | **CLI TypeScript** | `tools/jarvis.ts` | Node.js ≥ 22.6 (type stripping; diuji di Node 24) |
| 3 | **APK Android native** | `android/` → `installer/android/aplikasi.apk` | Android 6.0+ (minSdk 23) |

---

## 1. Fitur

- **HUD sci-fi**: orb reaktif di canvas, jam & tanggal, status sistem, cuaca,
  perangkat, pengingat, catatan, memori, log aktivitas, dan konsol terminal.
- **Chat hybrid**: router perintah lokal selalu tersedia; bila ada Ollama/Qwen
  atau endpoint OpenAI-compatible, pertanyaan bebas dijawab oleh model tersebut
  dan otomatis jatuh kembali ke router lokal bila gagal.
- **Suara dua arah**: pengenalan ucapan (Web Speech API di browser,
  `SpeechRecognizer` di APK) + text-to-speech, mode bangun (*wake word*
  "jarvis"), dan tombol uji suara.
- **Computer vision**: kamera belakang/depan via `getUserMedia`, overlay HUD,
  deteksi gerakan lokal di canvas, statistik kecerahan/kontras/warna/fps,
  snapshot, dan analisis bingkai. Deteksi gerakan + statistik di browser
  berjalan penuh di canvas tanpa dependensi; analisis gambar di server memakai
  Pillow (opsional). Deskripsi AI opsional lewat model visual Ollama
  (mis. `llava`, `qwen2.5vl`) atau model online.
- **Rumah pintar**: perangkat demo lokal (lampu, kipas, AC, dll.) yang bisa
  ditambah/dihapus, plus integrasi **Home Assistant** REST opsional (token
  disimpan lokal dan disamarkan saat dikembalikan API).
- **Produktivitas**: pengingat (relatif, jam tertentu, berulang harian/mingguan,
  bunyi + toast/ucapan saat jatuh tempo), catatan, memori fakta ("ingat bahwa
  ..."), nama panggilan, riwayat percakapan, ekspor/impor seluruh data.
- **Cuaca**: Open-Meteo tanpa API key, dengan cache lokal dan mode luring.
- **Tiga mode jalan**: web app dengan server, mode mandiri di browser
  (`localStorage` + router offline), dan APK mandiri yang tetap bisa memanggil
  Ollama/Open-Meteo/Home Assistant lewat jembatan HTTP native.
- **Bahasa antarmuka Indonesia**, responsif untuk desktop, tablet, dan ponsel.

---

## 2. Menjalankan

### 2.1 Linux / macOS / Termux

```bash
cd JARVIS_AI
chmod +x run.sh
./run.sh                 # http://127.0.0.1:8787/
./run.sh 9000            # ganti port
```

Atau langsung:

```bash
python3 server.py --host 127.0.0.1 --port 8787
python3 server.py --help
```

Opsi server: `--host`, `--port`, `--data <folder>`, `--open` (buka browser),
`--verbose` (log permintaan HTTP).

### 2.2 Windows

Klik dua kali `run.bat`, atau:

```bat
py -3 server.py --port 8787 --open
```

### 2.3 Termux (Android, tanpa root)

```bash
pkg install git -y   # bila mengambil dari repo
cd JARVIS_AI
bash install-termux.sh            # Python + Termux:API
bash install-termux.sh --vision   # opsional: Pillow untuk analisis gambar server
bash install-termux.sh --cli      # opsional: Node.js untuk CLI
bash install-termux.sh --all      # semuanya
./run.sh
```

Termux:API dipakai untuk membuka URL otomatis (`termux-open-url`) dan membaca
baterai (`termux-battery-status`) bila tersedia.

### 2.4 APK Android

APK siap pasang ada di **`installer/android/aplikasi.apk`** (salinan build ada
di `android/aplikasi.apk`).

```bash
adb install -r installer/android/aplikasi.apk
```

Atau salin APK ke ponsel lalu buka dan izinkan pemasangan dari sumber tidak
dikenal. Saat pertama dibuka, izinkan **Kamera** dan **Mikrofon**.

APK berjalan **mandiri** dari `file:///android_asset/www/index.html`:

- Data (pengaturan, chat, catatan, pengingat, perangkat) tersimpan di
  `localStorage` WebView.
- AI, cuaca, dan Home Assistant diakses lewat jembatan native
  `JarvisNative.httpFetch` (tidak terhalang CORS `file://`).
- Suara memakai `SpeechRecognizer` + `TextToSpeech` bawaan Android melalui
  `window.JarvisVoice.*`.
- Untuk Ollama dari ponsel, isi URL Ollama di **Pengaturan → AI** dengan alamat
  komputer di jaringan yang sama (mis. `http://192.168.1.20:11434`), bukan
  `127.0.0.1`. Di emulator Android gunakan `http://10.0.2.2:11434`.
  Layanan pengenalan suara Android (Google/Speech Services) sebaiknya terpasang
  dan daring untuk fitur dengar.

---

## 3. Otak AI hibrida

Atur di **Pengaturan → Mesin AI** atau lewat `config`:

| `ai.mode` | Perilaku |
| --- | --- |
| `auto` (bawaan) | Ollama bila tersedia → endpoint OpenAI-compatible bila dikonfigurasi → router lokal |
| `offline` | Hanya router perintah lokal (tanpa jaringan) |
| `ollama` | Wajib Ollama; bila gagal jatuh ke router lokal |
| `openai` | Wajib endpoint OpenAI-compatible; bila gagal jatuh ke router lokal |

Router lokal menangani salam, jam/tanggal, matematika aman (tanpa `eval`),
pengingat, catatan, memori, status sistem, cuaca, kamera/vision, dan perintah
rumah pintar. Pertanyaan bebas yang tidak dikenali diteruskan ke model AI aktif;
bila tidak ada model, JARVIS menjawab dengan panduan singkat.

### Ollama (lokal)

```bash
ollama pull qwen2.5:3b          # model chat ringan
ollama pull llava:7b            # opsional: model visual
```

URL bawaan `http://127.0.0.1:11434`. Model dipilih otomatis (prioritas `qwen`,
`llama`, `mistral`, …), atau tentukan manual di `ai.ollama_model`. Model visual
dipilih dari nama yang mengandung `llava`, `vision`, `qwen2.5vl`, dsb. atau
diisi di `ai.ollama_vision_model`.

### OpenAI-compatible (opsional)

Isi `ai.openai_base` (mis. `https://api.openai.com/v1` atau server kompatibel
lain), `ai.openai_key`, dan `ai.openai_model`. Kunci disimpan di
`data/config.json` dan tidak pernah dikembalikan utuh oleh API (`openai_key_set`
saja). JARVIS tidak mengirim data ke luar kecuali Anda mengaktifkan mode ini.

---

## 4. CLI TypeScript

Tanpa dependensi dan tanpa proses build — Node menjalankan `.ts` langsung.

```bash
cd JARVIS_AI
node tools/jarvis.ts help
node tools/jarvis.ts status
node tools/jarvis.ts ask "berapa 12 kali 8"
node tools/jarvis.ts chat halo jarvis
node tools/jarvis.ts devices
node tools/jarvis.ts on "lampu ruang tamu"
node tools/jarvis.ts remind "minum obat" --in 15m
node tools/jarvis.ts note "beli susu"
node tools/jarvis.ts remember "saya suka kopi tubruk"
node tools/jarvis.ts config set ai.mode auto
```

Opsi global: `--url http://127.0.0.1:8787`, `--json`, `--timeout 65000`.
Daftar lengkap perintah ada di [docs/PERINTAH.md](docs/PERINTAH.md).

---

## 5. Pengujian

```bash
# Python (97 tes): store, scheduler, brain, smarthome, vision, HTTP API
python3 -m unittest discover -s tests -v

# Node/TypeScript (14 tes): klien HTTP mock server + CLI
cd tools && npm test        # setara: node --test tests/*.test.ts
```

Tes Python memakai `data` sementara (tidak menyentuh data asli) dan jaringan
hanya dipakai pada tes yang relevan dengan fallback aman.

---

## 6. Build ulang APK

Alat yang diperlukan (tanpa Gradle): `aapt`, `javac`, `dalvik-exchange`,
`zipalign`, `apksigner`, `keytool`.

```bash
cd JARVIS_AI
bash android/siapkan-aset.sh     # salin app/ → android/assets/www/
bash android/build.sh            # hasil: android/aplikasi.apk + installer/android/
```

`build.sh` membutuhkan `android.jar` API 23 — letakkan di
`android/sdk_android.jar`, pasang lewat Android SDK, atau arahkan variabel
`ANDROID_JAR`. APK ditandatangani dengan `android/jarvis.keystore` (dibuat
otomatis bila belum ada; sandi bawaan `jarvis123`, dapat diganti lewat
`KEYSTORE_PASS`). Keystore dan `sdk_android.jar` tidak disertakan di repositori
karena bersifat lokal. Build berikutnya otomatis menyalin APK ke
`installer/android/aplikasi.apk`.

Setelah mengubah `app/`, jalankan `siapkan-aset.sh` lalu `build.sh` agar APK
memuat UI terbaru.

---

## 7. Struktur proyek

```
JARVIS_AI/
├── server.py                 # server HTTP stdlib + API /api/* + file statis
├── jarvis/                   # inti Python
│   ├── app.py                # orkestrasi layanan & status
│   ├── brain.py              # router perintah lokal + fallback AI
│   ├── ai.py                 # Ollama / OpenAI-compatible / status
│   ├── vision.py             # analisis gambar & gerakan
│   ├── smarthome.py          # perangkat demo + Home Assistant
│   ├── scheduler.py          # pengingat & event
│   ├── system.py             # CPU/RAM/disk/baterai/suhu
│   ├── weather.py            # Open-Meteo + cache
│   ├── config.py             # konfigurasi tervalidasi
│   └── store.py              # JSON atomik
├── app/                      # UI web statis (HTML/CSS/JS, PWA)
├── tools/                    # CLI TypeScript + tes node
├── tests/                    # 97 tes Python
├── android/                  # proyek APK WebView + Java
├── installer/android/        # APK siap pasang
├── docs/                     # PANDUAN PDF, ARSITEKTUR.md, PERINTAH.md
├── data/                     # data lokal (dibuat saat jalan)
├── run.sh · run.bat · install-termux.sh
└── README.md
```

---

## 8. Data, privasi, dan cadangan

- Semua data server ada di `data/`: `config.json`, `devices.json`,
  `reminders.json`, `notes.json`, `facts.json`, `history.json`, `logs.json`,
  `weather.json`. Penulisan atomik (file sementara + `os.replace`).
- APK/mode mandiri memakai kunci `jarvis.v1.*` di `localStorage`.
- **Ekspor** menghasilkan JSON berisi pengaturan (rahasia disamarkan), riwayat,
  catatan, pengingat, fakta, perangkat, dan log; **Impor** memulihkannya.
  Di APK, cadangan disimpan ke folder aplikasi lewat `JarvisNative.simpanBerkas`.
- Server hanya mendengarkan `127.0.0.1` secara bawaan. Jika memakai
  `--host 0.0.0.0`, lindungi jaringannya sendiri karena API tidak memakai login.

## 9. Batasan yang perlu diketahui

- Di server, analisis gambar (`/api/vision/analyze`) membutuhkan Pillow; tanpa
  Pillow endpoint mengembalikan pesan untuk memasangnya. Deteksi gerakan dan
  statistik di UI tetap berjalan lokal di browser/WebView.
- Tanpa Ollama/model online, pertanyaan bebas di luar router lokal tidak
  dijawab sebagai pengetahuan umum.
- Pengenalan suara browser membutuhkan dukungan Web Speech API (Chrome/Edge);
  di APK memakai layanan pengenalan suara Android.
- Integrasi Home Assistant membutuhkan URL dan token akses jangka panjang yang
  dapat diakses dari perangkat; perangkat demo tetap tersedia sebagai fallback.
- Cuaca membutuhkan internet saat cache kosong/kedaluwarsa; data terakhir
  ditampilkan bila jaringan terganggu.

Dokumentasi lanjutan: [docs/ARSITEKTUR.md](docs/ARSITEKTUR.md) ·
[docs/PERINTAH.md](docs/PERINTAH.md)
