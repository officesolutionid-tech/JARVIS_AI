# Daftar Perintah JARVIS AI

Semua contoh dapat diketik di kolom chat UI, dikirim lewat `POST /api/chat`,
atau dijalankan lewat CLI (`node tools/jarvis.ts ask "..."`). Router lokal
memproses perintah ini tanpa internet.

## 1. Sapaan & identitas

| Perintah | Hasil |
| --- | --- |
| `halo jarvis` / `selamat pagi` | Salam + tanggal & jam (zona waktu di pengaturan). |
| `halo jarvis, nyalakan lampu ruang tamu` | Salam dipotong, perintah rumah dijalankan. |
| `kamu siapa?` / `apa itu jarvis?` | Penjelasan singkat tentang JARVIS. |
| `apa yang bisa kamu lakukan?` / `bantuan` | Daftar kemampuan dan contoh perintah. |
| `terima kasih` | Balasan ramah. |
| `selamat tinggal` / `sampai jumpa` | Salam penutup (aplikasi tetap berjalan). |
| `lelucon` / `bercanda` | Lelucon singkat. |
| `oke` / `siap` / `baik` | Konfirmasi. |

## 2. Waktu & matematika

| Perintah | Hasil |
| --- | --- |
| `jam berapa sekarang?` | Jam sekarang. |
| `tanggal berapa hari ini?` / `hari apa sekarang?` | Tanggal dan nama hari. |
| `berapa 12 kali 8` | `Hasilnya 96.` |
| `hitung (25 + 17) / 6` | Operasi aritmetika. |
| `akar 144` | `Hasilnya 12.` |
| `2 pangkat 10` | `Hasilnya 1024.` |
| `15% dari 200000` | `Hasilnya 30000.` |
| `berapa 2 tambah 3` | `Hasilnya 5.` |

Operator yang dikenali: `+ - * / % **` (kata: tambah, ditambah, kali,
dikali, bagi, dibagi, kurang, dikurangi, pangkat), fungsi `sqrt`, `abs`, `sin`,
`cos`, `tan`, `log`, `ln`. Evaluasi memakai AST whitelist — kode arbitrer
ditolak.

## 3. Pengingat

| Perintah | Hasil |
| --- | --- |
| `ingatkan saya 10 menit lagi minum` | Pengingat relatif 10 menit. |
| `ingatkan saya dalam 2 jam rapat` | Pengingat 2 jam lagi. |
| `alarm jam 07:00 besok olahraga` | Pengingat absolut (besok jika jam sudah lewat). |
| `ingatkan saya setelah 30 detik cek oven` | Salah ketik ringan tetap terdeteksi selama kata kuncinya benar. |
| `ingatkan saya setiap hari jam 07:00 minum obat` | Berulang harian. |
| `ingatkan saya tiap minggu jam 08:00 bersih-bersih` | Berulang mingguan. |
| `pengingat apa saja?` / `daftar pengingat` | Daftar pengingat aktif. |
| `hapus pengingat` / `batalkan pengingat nomor 1` | Hapus pengingat aktif (default yang paling dekat). |

Satuan relatif: `detik`, `menit`, `jam` (atau singkatan Inggris `sec`, `min`,
`hr`). Saat jatuh tempo, UI menampilkan toast, pesan di chat, dan membacakan
pengingat bila suara aktif.

## 4. Catatan

| Perintah | Hasil |
| --- | --- |
| `catat beli susu dan telur` | Menambah catatan. |
| `catatan apa saja?` / `tampilkan catatan` | Menampilkan catatan terbaru. |
| `hapus catatan 2` | Menghapus catatan nomor 2. |

Catatan juga bisa ditambah/dihapus lewat panel **Catatan & Memori** di HUD.

## 5. Memori & nama panggilan

| Perintah | Hasil |
| --- | --- |
| `nama saya Budi` / `panggil saya Budi` | Mengubah `user_name` di pengaturan. |
| `siapa nama saya?` | Menyebut nama panggilan. |
| `ingat bahwa saya suka kopi tubruk` / `ingat saya suka kopi` | Menyimpan fakta ke memori. |
| `apa yang kamu ingat?` / `memori` | Menampilkan fakta tersimpan. |
| `lupakan bahwa saya suka kopi` | Menghapus fakta yang cocok. |

## 6. Rumah pintar

Perangkat demo bawaan (7): Lampu Ruang Tamu, Lampu Kamar, Lampu Dapur (`light`),
Kipas Angin (`fan`), AC Kamar (`ac`), TV Ruang Tamu (`tv`), dan Colokan Meja
(`plug`). Daftar dapat berubah bila Home Assistant terhubung.

| Perintah | Hasil |
| --- | --- |
| `status rumah` / `daftar perangkat` | Ringkasan semua perangkat. |
| `nyalakan lampu ruang tamu` | Menyalakan lampu (level tersimpan, default 80%). |
| `matikan semua lampu` | Mematikan semua perangkat bertipe lampu. |
| `nyalakan semua` | Menyalakan semua perangkat yang bisa dinyalakan. |
| `matikan kipas` | Mematikan kipas. |
| `atur lampu kamar 50` / `atur lampu kamar 50%` | Tingkat 50%. |
| `atur ac kamar ke 22` / `atur ac kamar 22 derajat` | Suhu AC 22°C. |

Nama perangkat dicocokkan dengan nama, ruang, tipe, alias, dan entity id.
Kesalahan ketik ringan ditoleransi, tetapi kata yang jauh berbeda tidak akan
mengendalikan perangkat lain.

## 7. Sistem & cuaca

| Perintah | Hasil |
| --- | --- |
| `status sistem` / `cek cpu` / `ram` | CPU, RAM, penyimpanan, baterai, suhu. |
| `baterai` | Persentase baterai (server: Termux/psutil; APK: native; browser: Battery API). |
| `cuaca` / `prakiraan` / `hujan` | Cuaca Open-Meteo untuk kota di pengaturan `weather.city` (dengan cache). |

## 8. Kamera & vision

| Perintah | Hasil |
| --- | --- |
| `nyalakan kamera` / `buka kamera` | Menyalakan kamera dan membuka tab Vision. |
| `matikan kamera` / `tutup vision` | Mematikan kamera. |
| `foto` / `snapshot` | Mengambil snapshot dari kamera. |
| `apa yang kamu lihat?` / `lihat sekitar` / `pindai` | Menganalisis bingkai kamera saat ini. |
| `kamera` | Membuka panel kamera tanpa menyalakan. |

Hasil analisis berisi statistik lokal (kecerahan, kontras, ketajaman, warna
dominan, gerakan) dan — bila `vision.ai_describe` aktif serta model visual
tersedia — deskripsi AI.

## 9. Perintah AI bebas

Kalimat yang tidak dikenali router diteruskan ke mesin AI aktif:

- **Ollama** (`ai.mode=auto|ollama`): `/api/chat` ke `ai.ollama_url` dengan
  model terpilih dan riwayat percakapan.
- **OpenAI-compatible** (`ai.mode=auto|openai`): `/chat/completions` ke
  `ai.openai_base` dengan `ai.openai_key` dan `ai.openai_model`.
- Bila gagal atau tidak ada model, JARVIS membalas bahwa mode AI sedang tidak
  tersedia dan menyarankan perintah lokal.

Contoh: `jelaskan cara kerja fotosintesis`, `buatkan puisi tentang hujan`,
`tuliskan rencana belajar bahasa Jepang 7 hari`.

## 10. Perintah CLI (`tools/jarvis.ts`)

```bash
node tools/jarvis.ts help
node tools/jarvis.ts health
node tools/jarvis.ts status
node tools/jarvis.ts chat halo jarvis
node tools/jarvis.ts chat                       # mode percakapan interaktif
node tools/jarvis.ts ask "berapa 12 kali 8"
node tools/jarvis.ts devices [--force]
node tools/jarvis.ts on "lampu ruang tamu"
node tools/jarvis.ts off semua
node tools/jarvis.ts set lampu kamar 50
node tools/jarvis.ts toggle "kipas angin"
node tools/jarvis.ts level "lampu dapur" 70
node tools/jarvis.ts temp "ac kamar" 23
node tools/jarvis.ts add-device "Kipas Kamar" --type fan --room Kamar
node tools/jarvis.ts del-device "kipas kamar"
node tools/jarvis.ts remind "minum obat" --in 15m [--repeat daily]
node tools/jarvis.ts remind "rapat" --at 09:30
node tools/jarvis.ts reminders
node tools/jarvis.ts remind-del <id>
node tools/jarvis.ts notes
node tools/jarvis.ts note "beli susu"
node tools/jarvis.ts note-del <id>
node tools/jarvis.ts facts
node tools/jarvis.ts remember "saya suka kopi tubruk"
node tools/jarvis.ts forget 2                  # indeks mulai 1
node tools/jarvis.ts history --limit 30
node tools/jarvis.ts clear
node tools/jarvis.ts weather [--force]
node tools/jarvis.ts ai-status [--force]
node tools/jarvis.ts ai-test
node tools/jarvis.ts logs --limit 30
node tools/jarvis.ts config
node tools/jarvis.ts config set ai.mode offline
node tools/jarvis.ts config set user_name Budi
node tools/jarvis.ts vision foto.jpg --prompt "Apa isi gambar ini?" --describe
```

Opsi global: `--url <URL>` (atau env `JARVIS_URL`), `--json`, `--timeout <ms>`.
Durasi `--in` menerima `s`, `m`, `h`, `d` (atau `detik`, `menit`, `jam`,
`hari`). `--at` memakai format `HH:MM`; jika sudah lewat, dijadwalkan besok.

## 11. Contoh API (`curl`)

```bash
BASE=http://127.0.0.1:8787

curl -s $BASE/api/health
curl -s $BASE/api/state
curl -s -X POST $BASE/api/chat -H 'Content-Type: application/json' \
     -d '{"text":"berapa 12 kali 8"}'
curl -s -X POST $BASE/api/chat -H 'Content-Type: application/json' \
     -d '{"text":"nyalakan lampu ruang tamu"}'
curl -s -X POST $BASE/api/devices/set -H 'Content-Type: application/json' \
     -d '{"id":"lampu-kamar","on":true,"level":45}'
curl -s -X POST $BASE/api/reminders -H 'Content-Type: application/json' \
     -d "{\"text\":\"minum obat\",\"due\":\"$(date -u -d '+15 minutes' +%Y-%m-%dT%H:%M:%SZ)\"}"
curl -s -X POST $BASE/api/config -H 'Content-Type: application/json' \
     -d '{"ai":{"mode":"offline"},"user_name":"Budi"}'
curl -s "$BASE/api/weather?force=1"
curl -s "$BASE/api/export" -o cadangan-jarvis.json
curl -s -X POST $BASE/api/import -H 'Content-Type: application/json' \
     --data-binary @cadangan-jarvis.json
```

Untuk gambar:

```bash
IMG=$(base64 -w0 foto.jpg)
curl -s -X POST $BASE/api/vision/analyze -H 'Content-Type: application/json' \
     -d "{\"image\":\"data:image/jpeg;base64,$IMG\",\"session\":\"curl\"}"
```

## 12. Pengaturan penting

| Kunci | Contoh nilai | Keterangan |
| --- | --- | --- |
| `assistant_name`, `user_name` | `JARVIS`, `Tuan` | Nama asisten & panggilan pengguna. |
| `wake_word` | `jarvis` | Kata bangun untuk mode suara. |
| `ai.mode` | `auto` / `offline` / `ollama` / `openai` | Pemilihan mesin AI. |
| `ai.ollama_url`, `ai.ollama_model` | `http://127.0.0.1:11434`, `qwen2.5:3b` | Ollama. |
| `ai.ollama_vision_model` | `llava:7b` | Model visual Ollama. |
| `ai.openai_base`, `ai.openai_key`, `ai.openai_model` | — | Endpoint OpenAI-compatible. |
| `voice.enabled`, `voice.auto_speak` | `true` | Suara & bacakan jawaban. |
| `vision.ai_describe` | `false` | Minta deskripsi AI saat analisis. |
| `home.ha_url`, `home.ha_token`, `home.demo` | — | Home Assistant + perangkat demo. |
| `weather.city`, `weather.lat`, `weather.lon` | `Jakarta`, `-6.2088`, `106.8456` | Lokasi cuaca. |
| `ui.reduced_motion` | `false` | Kurangi animasi HUD. |

Lewat CLI: `node tools/jarvis.ts config set <bagian.kunci> <nilai>`.
Lewat UI: tab **Pengaturan**.
