# Arsitektur JARVIS AI

Dokumen ini menjelaskan bagaimana tiga bentuk JARVIS (web app, CLI, APK)
berbagi inti yang sama, bagaimana data mengalir, dan kontrak antarmuka yang
perlu dijaga saat mengembangkan.

## 1. Gambaran besar

```
┌────────────────────────────┐        ┌──────────────────────────────┐
│  Browser (desktop/HP)      │        │  APK Android (WebView)       │
│  app/index.html + js/*     │        │  assets/www = salinan app/   │
│                             │        │  + JarvisNative (Java)       │
│  mode server ──► HTTP /api  │        │  mode mandiri (file://)      │
│  mode mandiri (localStorage)│        │  localStorage + JarvisNet    │
└─────────────┬──────────────┘        └──────────────┬───────────────┘
              │ fetch /api/*                          │ httpFetch (native)
              ▼                                       ▼
┌────────────────────────────┐        ┌──────────────────────────────┐
│ server.py (Python stdlib)   │        │ Ollama / Open-Meteo / HA     │
│  jarvis.app.JarvisApp       │        │ (langsung dari perangkat)    │
│  ├─ brain.py  router+AI     │        └──────────────────────────────┘
│  ├─ ai.py     Ollama/OpenAI │
│  ├─ vision.py analisis      │        ┌──────────────────────────────┐
│  ├─ smarthome.py demo+HA    │◄──────►│ data/*.json (atomik)         │
│  ├─ scheduler.py pengingat  │        └──────────────────────────────┘
│  ├─ weather.py cache        │
│  └─ system.py CPU/RAM/disk  │        ┌──────────────────────────────┐
└─────────────────────────────┘        │ tools/jarvis.ts (Node CLI)   │
                                       │ tools/client.ts ── HTTP /api │
                                       └──────────────────────────────┘
```

- **server.py** hanya memakai standard library. Pillow dipakai opsional oleh
  `jarvis/vision.py` untuk analisis gambar.
- **app/** adalah UI statis tanpa build step. Di server dilayani dari root `/`;
  di APK disalin ke `android/assets/www`.
- **tools/** adalah klien HTTP TypeScript tanpa dependensi; CLI memanggil API
  server yang sama seperti UI.

## 2. Modul Python

| Berkas | Tanggung jawab |
| --- | --- |
| `jarvis/store.py` | `JsonStore` dengan kunci, penulisan atomik (`tmp` + `os.replace`), dan reset. |
| `jarvis/config.py` | `DEFAULT_CONFIG`, validasi/klamp nilai, penggabungan parsial, penyamaran rahasia (`openai_key_set`, `ha_token_set`). |
| `jarvis/system.py` | Snapshot CPU (percent, cores, load), RAM, disk, uptime, suhu, baterai (termux/browser), jaringan. |
| `jarvis/weather.py` | Open-Meteo + geocoding, cache `data/weather.json`, fallback data lama (`stale`). |
| `jarvis/vision.py` | Decode data URL/base64, statistik kecerahan/kontras/ketajaman/warna dominan, cache bingkai per sesi untuk gerakan, deskripsi AI opsional. |
| `jarvis/smarthome.py` | Perangkat demo lokal, resolusi nama/alias/ruang dengan ambang fuzzy ketat, kontrol Home Assistant REST (`/api/states`, `/api/services/*`). |
| `jarvis/scheduler.py` | Thread pengingat: jatuh tempo, berulang (`daily`/`weekly`), daftar event ber-seq untuk UI. |
| `jarvis/ai.py` | Deteksi Ollama (`/api/tags`), pilih model chat/vision, panggil `/api/chat` / `/api/generate` / OpenAI `/chat/completions`, status 15 detik. |
| `jarvis/brain.py` | Router perintah lokal (salam, waktu, matematika aman AST, pengingat, catatan, memori, vision, rumah, sistem, cuaca) dan fallback ke `ai.py`. |
| `jarvis/app.py` | Merakit layanan, menyimpan state, chat dengan riwayat, ekspor/impor, event, log. |
| `server.py` | `ThreadingHTTPServer`, routing `/api/*`, file statis (dengan header Service-Worker), body maks 14 MB. |

### Alur chat

```
UI / CLI ──POST /api/chat {text}──► server.py ──► app.chat(text)
                                                     │
                                                     ▼
                                              brain.chat(text)
                                                     │
                      ┌──────────────────────────────┴───────────────────────────┐
                      ▼                                                          ▼
              router lokal (intent)                              pertanyaan bebas
          salam, jam, math, pengingat, ...                           │
          → langsung balas source=offline                             ▼
                                                   AI aktif? (Ollama → OpenAI → offline)
                                                        │                    │
                                                        ▼                    ▼
                                                  source=ollama/openai   offline_fallback
                                                   (gagal → fallback)
```

Semua hasil memuat `{ok, reply, intent, source, actions, data?}`. `actions`
menjadi perintah UI (`ui` tab, `camera`, `devices`, `reminders`, `system`,
`weather`, `toast`, `clock`). Riwayat disimpan di `data/history.json`.

### Penyimpanan

`data/` (default `./data`, dapat diganti `--data`):

- `config.json` — konfigurasi tervalidasi.
- `history.json` — riwayat percakapan (dibatasi di brain/app).
- `notes.json`, `facts.json`, `reminders.json`, `devices.json`.
- `logs.json` — aktivitas singkat.
- `weather.json` — cache cuaca.

Semua akses lewat `JsonStore` dengan salinan data dan kunci tulis.

## 3. API HTTP

Semua respons JSON memakai `{ok: ...}`; kegagalan memakai status HTTP + `error`.

| Metode | Path | Keterangan |
| --- | --- | --- |
| GET | `/api/health` | Versi, waktu, status hidup. |
| GET | `/api/state` | Payload awal UI: config publik, ai, system, cuaca, perangkat, pengingat, catatan, fakta, riwayat, log, event. |
| GET | `/api/system` | Snapshot sistem terbaru. |
| GET | `/api/ai/status[?force=1]` | Status mesin AI (Ollama/OpenAI/vision). |
| POST | `/api/ai/test` | Uji koneksi/panggilan model aktif. |
| GET/POST | `/api/config` | Baca / ubah pengaturan (parsial, tervalidasi). |
| POST | `/api/config/reset` | Kembalikan bawaan. |
| POST | `/api/chat` | `{text}` → balasan JARVIS. |
| GET/DELETE | `/api/chat/history[?limit=N]` | Riwayat / hapus semua. |
| POST | `/api/chat/clear` | Hapus riwayat. |
| GET | `/api/devices[?force=1]` | Daftar perangkat + sumber + error HA. |
| POST | `/api/devices` | Tambah perangkat demo `{name,type,room,aliases}`. |
| POST | `/api/devices/toggle` | `{id}` balik status. |
| POST | `/api/devices/set` | `{id,on?,level?,temperature?}`. |
| POST | `/api/devices/sync` | Sinkronisasi paksa Home Assistant. |
| DELETE | `/api/devices/<id>` | Hapus perangkat demo. |
| GET/POST | `/api/reminders` | Daftar / tambah `{text,due,repeat}`. |
| POST | `/api/reminders/clear` | Bersihkan pengingat yang sudah berbunyi. |
| DELETE | `/api/reminders/<id>` | Hapus pengingat. |
| GET | `/api/events[?after=N]` | Event berurutan (mis. pengingat jatuh tempo). |
| GET/POST | `/api/notes` | Daftar / tambah `{text}`. |
| DELETE | `/api/notes/<id>` | Hapus catatan. |
| GET/POST | `/api/facts` | Daftar / tambah `{text}`. |
| DELETE | `/api/facts/<index>` | Hapus fakta berdasarkan indeks 0-based. |
| GET | `/api/weather[?force=1]` | Cuaca (cache). |
| GET | `/api/weather/search?q=...` | Cari kota. |
| GET | `/api/logs?limit=N` | Log aktivitas. |
| POST | `/api/vision/analyze` | `{image: dataURL, session?, describe?, prompt?}`. |
| POST | `/api/tts` | TTS server opsional (pemutar eksternal bila tersedia). |
| GET | `/api/export` | Unduh cadangan JSON (`Content-Disposition`). |
| POST | `/api/import` | Impor cadangan tervalidasi. |

## 4. UI web (`app/`)

- `index.html` — satu halaman; tab HUD, Vision, Chat, Rumah, Pengaturan (dock
  bawah di layar kecil), modal pengaturan, layar boot.
- `css/style.css` — tema HUD gelap, variabel warna sian, grid responsif,
  `prefers-reduced-motion`, dukungan `env(safe-area-inset-bottom)`.
- `js/api.js` — `JarvisAPI` (deteksi server, `call()`), `JarvisNet.request`
  (fetch atau `JarvisNative.httpFetch`), `JarvisNativeBridge.onHttp`.
- `js/offline.js` — `JarvisOffline` (localStorage `jarvis.v1.*`, config,
  riwayat, catatan, pengingat, perangkat, fakta, cuaca, ekspor/impor) dan
  `JarvisOfflineBrain` (router cermin `brain.py`, panggilan AI langsung).
- `js/voice.js` — `JarvisVoiceAPI`: Web Speech atau native; fungsi callback
  `window.JarvisVoice.onResult/onStatus/onError/onDoneSpeaking`.
- `js/vision.js` — `JarvisVisionAPI`: `getUserMedia`, overlay canvas, motion
  detection (frame grayscale 160×120), fps, snapshot, analisis server/mandiri.
- `js/hud.js` — `JarvisHUD`: orb canvas reaktif (status idle/mendengar/
  berbicara/berpikir) + partikel.
- `js/app.js` — orkestrator: boot, state server/mandiri, polling ringan, chat,
  suara, vision, rumah, pengingat, catatan, pengaturan, ekspor/impor.
- `sw.js` + `manifest.webmanifest` — PWA untuk pemakaian lewat HTTP; tidak
  aktif di `file://`.

### Mode server vs mandiri

`JarvisAPI.detect()` memanggil `/api/health` dengan timeout singkat. Jika
gagal atau protokol `file:`, aplikasi masuk mode mandiri: data dari
`localStorage`, router memakai `JarvisOfflineBrain`, panggilan AI/Ollama,
cuaca, dan Home Assistant langsung lewat `JarvisNet` (di browser memakai
`fetch`; di APK memakai jembatan native sehingga tidak terkena CORS).

## 5. Jembatan Android (`JarvisNative`)

`MainActivity.java` menambahkan objek Java ke WebView dengan nama
`JarvisNative`. Semua metode `@JavascriptInterface` dipanggil dari thread
JavaBridge, sehingga operasi UI/suara di-`runOnUiThread`.

| Metode JS | Perilaku native |
| --- | --- |
| `httpFetch(id, method, url, headersJson, body)` | `HttpURLConnection` di thread terpisah, timeout 15 dtk/70 dtk, balasan via `JarvisNativeBridge.onHttp(id, status, body)`. URL hanya `http/https`. |
| `startListening()` / `stopListening()` | `SpeechRecognizer` bahasa `id-ID`; hasil → `JarvisVoice.onResult(teks, final)`, status → `onStatus("mendengar"/"berhenti"/...)`. Izin mikrofon diminta saat perlu. |
| `tts(teks)` / `stopTts()` | `TextToSpeech` (`id-ID`), `QUEUE_FLUSH`; selesai → `JarvisVoice.onDoneSpeaking()`. |
| `vibrate(ms)` | `Vibrator` (10–1000 ms). |
| `battery()` | JSON `{percent, charging, status, temperature, source}` dari sticky `ACTION_BATTERY_CHANGED`. |
| `deviceInfo()` | JSON `{manufacturer, brand, model, device, android, sdk, package, native}`. |
| `simpanBerkas(nama, isi)` | Tulis teks ke `Android/data/com.jarvis.ai/files/JARVIS/<nama>`; mengembalikan path. |
| `bukaTautan(url)` | Buka URL via Intent. |
| `versi()` | Versi aplikasi. |

WebView mengaktifkan JavaScript, DOM storage, akses file aset, pemutaran
media tanpa gestur, dan `WebChromeClient.onPermissionRequest` yang memberi izin
kamera/mikrofon halaman bila izin aplikasi sudah diberikan. Tautan eksternal
dibuka di browser; tombol kembali dua kali untuk keluar.

Izin Android: `INTERNET`, `ACCESS_NETWORK_STATE`, `CAMERA`, `RECORD_AUDIO`,
`VIBRATE`, `WAKE_LOCK`; `usesCleartextTraffic=true` agar server lokal HTTP
bisa dihubungi. `minSdk 23`, `targetSdk 35`.

## 6. CLI TypeScript (`tools/`)

- `client.ts` — `JarvisClient` dengan `request()`/`api()`, timeout via
  `AbortController`, error terstruktur `JarvisApiError {status, payload}`,
  dan metode untuk seluruh endpoint utama.
- `jarvis.ts` — parser argumen kecil, perintah `chat/ask/status/health/
  devices/on/off/set/toggle/level/temp/add-device/del-device/remind/...`,
  keluaran manusiawi atau `--json`.
- Dijalankan langsung oleh Node ≥ 22.6 berkat *type stripping*; `package.json`
  hanya berisi skrip tes dan metadata (`"type": "module"`).
- `tools/tests/client.test.ts` memakai server HTTP tiruan (`node:http`) untuk
  menguji jalur sukses, error, timeout, URL encoding, dan pemanggilan CLI.

## 7. Keputusan desain & batasan

- **Tanpa dependensi wajib**: memudahkan jalan di Termux dan desktop.
- **Router lokal lebih dulu**: perintah penting (rumah, pengingat, math) tidak
  bergantung pada model AI; AI hanya untuk pertanyaan bebas.
- **Keamanan**: matematika dievaluasi dengan AST whitelist (bukan `eval`);
  rahasia tidak dikembalikan API; URL HTTP native dibatasi `http/https`; badan
  permintaan dibatasi 14 MB (server) dan 8 MB (respons native).
- **Android API 23**: `android/sdk_android.jar` adalah stub API 23; hindari API
  Java Android di atas 23 agar `aapt`/`javac` tetap kompatibel. `targetSdk 35`
  tetap ditulis di manifest.
- **Tanpa build step UI**: perubahan `app/` langsung terlihat di server; untuk
  APK jalankan `siapkan-aset.sh` lalu `build.sh`.
