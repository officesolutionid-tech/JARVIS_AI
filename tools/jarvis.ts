#!/usr/bin/env node
/* JARVIS CLI — kendalikan JARVIS AI lokal dari terminal (TypeScript, tanpa dependensi).
 *
 * Contoh:
 *   node tools/jarvis.ts chat halo jarvis
 *   node tools/jarvis.ts ask "berapa 12 kali 8"
 *   node tools/jarvis.ts status
 *   node tools/jarvis.ts devices
 *   node tools/jarvis.ts on lampu ruang tamu
 *   node tools/jarvis.ts remind "minum obat" --in 15m
 *   node tools/jarvis.ts chat            (mode percakapan interaktif)
 * Opsi global: --url http://127.0.0.1:8787  --json
 */

import * as readline from "node:readline";
import process from "node:process";
import { JarvisApiError, JarvisClient, type ChatResult, type Device, type Reminder } from "./client.ts";

interface ParsedArgs {
  flags: Record<string, string | boolean>;
  command: string;
  args: string[];
}

const VALUE_FLAGS = new Set([
  "url",
  "in",
  "at",
  "due",
  "repeat",
  "room",
  "type",
  "aliases",
  "level",
  "temp",
  "timeout",
  "limit",
  "prompt",
]);

function parseArgv(argv: string[]): ParsedArgs {
  const flags: Record<string, string | boolean> = {};
  const positional: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (token === "--") {
      positional.push(...argv.slice(i + 1));
      break;
    }
    if (token === "--json" || token === "-j") {
      flags.json = true;
      continue;
    }
    if (token === "--help" || token === "-h") {
      flags.help = true;
      continue;
    }
    if (token === "--force" || token === "-f") {
      flags.force = true;
      continue;
    }
    if (token.startsWith("--")) {
      const eq = token.indexOf("=");
      if (eq >= 0) {
        flags[token.slice(2, eq)] = token.slice(eq + 1);
        continue;
      }
      const name = token.slice(2);
      if (VALUE_FLAGS.has(name) && i + 1 < argv.length) {
        flags[name] = argv[++i];
        continue;
      }
      flags[name] = true;
      continue;
    }
    if (token === "-u" && i + 1 < argv.length) {
      flags.url = argv[++i];
      continue;
    }
    positional.push(token);
  }
  return { flags, command: (positional[0] || "").toLowerCase(), args: positional.slice(1) };
}

function flagString(flags: Record<string, string | boolean>, name: string): string | undefined {
  const value = flags[name];
  return typeof value === "string" ? value : undefined;
}

function flagNumber(flags: Record<string, string | boolean>, name: string, fallback: number): number {
  const raw = flagString(flags, name);
  if (raw == null) return fallback;
  const n = Number(raw);
  return Number.isFinite(n) ? n : fallback;
}

const HELP = `JARVIS CLI — asisten pribadi lokal dari terminal

Pemakaian:
  node tools/jarvis.ts <perintah> [argumen...] [--url URL] [--json]

Perintah:
  chat [teks...]              Kirim pesan (tanpa teks = mode percakapan interaktif)
  ask <teks...>               Satu pertanyaan lalu cetak jawaban
  status                      Ringkasan sistem, AI, cuaca, perangkat, pengingat
  health                      Cek koneksi server
  devices [--force]           Daftar perangkat rumah
  on <nama...>                Nyalakan perangkat (via otak JARVIS)
  off <nama...>               Matikan perangkat
  set <nama...> <nilai>       Atur tingkat lampu/kipas (%) atau suhu AC (°C)
  toggle <nama|id>            Balik status perangkat
  level <nama|id> <0-100>     Atur tingkat langsung
  temp <nama|id> <16-30>      Atur suhu AC langsung
  add-device <nama...> [--type light|fan|ac|tv|plug|switch] [--room RUANG]
  del-device <nama|id>        Hapus perangkat demo
  remind <teks...> --in 15m | --at 07:30 [--repeat daily|weekly]
  reminders                   Daftar pengingat
  remind-del <id>             Hapus pengingat
  notes                       Daftar catatan
  note <teks...>              Tambah catatan
  note-del <id>               Hapus catatan
  facts                       Daftar memori JARVIS
  remember <teks...>          Simpan memori ("ingat bahwa ...")
  forget <indeks>             Hapus memori berdasarkan indeks (mulai 1)
  history [--limit N]         Riwayat percakapan
  clear                       Hapus riwayat percakapan
  weather [--force]           Info cuaca (Open-Meteo)
  ai-status [--force]         Status Ollama / API AI
  ai-test                     Uji koneksi model AI
  logs [--limit N]            Log aktivitas server
  config [get]                Tampilkan pengaturan (rahasia disamarkan)
  config set <bagian.kunci> <nilai>   Ubah pengaturan, mis. ai.mode offline
  vision <berkas.jpg> [--prompt "..."] [--describe]  Analisis gambar lokal
  help                        Bantuan ini

Opsi global:
  --url <URL>     URL server (default: env JARVIS_URL atau http://127.0.0.1:8787)
  --json          Keluaran JSON mentah
  --timeout <ms>  Batas waktu permintaan (default 65000)
`;

function stampDue(value: string): string {
  const d = new Date(value);
  if (!Number.isFinite(d.getTime())) return value;
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const tomorrow = new Date(now.getTime() + 86400000);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  if (sameDay) return `pukul ${hh}:${mm}`;
  if (d.toDateString() === tomorrow.toDateString()) return `besok pukul ${hh}:${mm}`;
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")} ${hh}:${mm}`;
}

function printChat(res: ChatResult): void {
  const tag = [res.source, res.intent].filter(Boolean).join(" · ");
  console.log(`JARVIS${tag ? ` [${tag}]` : ""}> ${res.reply}`);
}

function deviceStatus(d: Device): string {
  const power = d.on ? "ON " : "OFF";
  if (d.type === "ac" && d.temperature != null) return `${power} · ${d.temperature}°C`;
  if ((d.type === "light" || d.type === "fan") && d.level != null) return `${power} · ${d.level}%`;
  return power;
}

function printDevices(devices: Device[], source?: string): void {
  if (source) console.log(`Sumber: ${source}`);
  if (!devices.length) {
    console.log("Belum ada perangkat terdaftar.");
    return;
  }
  const idW = Math.max(4, ...devices.map((d) => d.id.length));
  const nameW = Math.max(4, ...devices.map((d) => d.name.length));
  const roomW = Math.max(4, ...devices.map((d) => (d.room || "-").length));
  console.log(`${"ID".padEnd(idW)}  ${"NAMA".padEnd(nameW)}  ${"RUANG".padEnd(roomW)}  ${"TIPE".padEnd(6)}  STATUS`);
  console.log(`${"-".repeat(idW)}  ${"-".repeat(nameW)}  ${"-".repeat(roomW)}  ${"-".repeat(6)}  ${"-".repeat(16)}`);
  for (const d of devices) {
    console.log(
      `${d.id.padEnd(idW)}  ${d.name.padEnd(nameW)}  ${(d.room || "-").padEnd(roomW)}  ${d.type.padEnd(6)}  ${deviceStatus(d)}`,
    );
  }
}

function printReminders(reminders: Reminder[]): void {
  const pending = reminders.filter((r) => !r.fired);
  const fired = reminders.filter((r) => r.fired);
  if (!reminders.length) {
    console.log("Belum ada pengingat.");
    return;
  }
  console.log(`Pengingat aktif: ${pending.length}`);
  for (const r of reminders.slice().sort((a, b) => String(a.due).localeCompare(String(b.due)))) {
    const rep = r.repeat && r.repeat !== "none" ? ` (${r.repeat})` : "";
    const mark = r.fired ? "✓" : "⏰";
    console.log(`  ${mark} ${r.id}  ${stampDue(r.due).padEnd(20)}  ${r.text}${rep}${r.fired ? " [sudah]" : ""}`);
  }
  if (fired.length > 20) console.log(`  … ${fired.length - 20} pengingat lama lainnya`);
}

function parseDurationMs(text: string): number | null {
  const m = /^(\d+)\s*(s|m|h|d|detik|menit|jam|hari)$/i.exec(text.trim());
  if (!m) return null;
  const n = Number(m[1]);
  const unit = m[2].toLowerCase();
  const factor =
    unit === "s" || unit === "detik"
      ? 1000
      : unit === "m" || unit === "menit"
        ? 60000
        : unit === "h" || unit === "jam"
          ? 3600000
          : 86400000;
  return n * factor;
}

function computeDue(flags: Record<string, string | boolean>): Date {
  const dueFlag = flagString(flags, "due");
  if (dueFlag) {
    const d = new Date(dueFlag);
    if (!Number.isFinite(d.getTime())) throw new Error(`Format --due tidak valid: ${dueFlag}`);
    return d;
  }
  const inFlag = flagString(flags, "in");
  if (inFlag) {
    const ms = parseDurationMs(inFlag);
    if (ms == null) throw new Error(`Format --in tidak valid: ${inFlag}. Contoh: 10m, 1h, 30s, 1d.`);
    return new Date(Date.now() + ms);
  }
  const atFlag = flagString(flags, "at");
  if (atFlag) {
    const m = /^(\d{1,2})[:.](\d{2})$/.exec(atFlag.trim());
    if (!m) throw new Error(`Format --at tidak valid: ${atFlag}. Contoh: 07:30.`);
    const hour = Number(m[1]);
    const minute = Number(m[2]);
    if (hour > 23 || minute > 59) throw new Error(`Jam --at tidak valid: ${atFlag}`);
    const d = new Date();
    d.setHours(hour, minute, 0, 0);
    if (d.getTime() <= Date.now()) d.setDate(d.getDate() + 1);
    return d;
  }
  throw new Error("Tentukan waktu: --in 10m, --at 07:30, atau --due <ISO>.");
}

async function resolveDevice(client: JarvisClient, query: string): Promise<Device> {
  const { devices } = await client.devices();
  const q = query.trim().toLowerCase();
  if (!q) throw new Error("Sebutkan nama atau id perangkat.");
  let found = devices.find((d) => d.id.toLowerCase() === q || d.name.toLowerCase() === q);
  if (!found) {
    found = devices.find(
      (d) =>
        d.id.toLowerCase().includes(q) ||
        d.name.toLowerCase().includes(q) ||
        (d.room || "").toLowerCase().includes(q),
    );
  }
  if (!found) throw new Error(`Perangkat "${query}" tidak ditemukan.`);
  return found;
}

async function repl(client: JarvisClient): Promise<void> {
  const interactive = !!process.stdin.isTTY;
  console.log("Mode percakapan JARVIS. Ketik 'keluar' untuk berhenti.");
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
    terminal: interactive,
  });
  if (interactive) rl.setPrompt("Anda> ");
  else rl.setPrompt("");
  const ask = () => {
    if (interactive) rl.prompt();
  };
  ask();
  for await (const line of rl) {
    const text = line.trim();
    if (["keluar", "exit", "quit"].includes(text.toLowerCase())) break;
    if (text) {
      try {
        const res = await client.chat(text);
        if (interactive) process.stdout.write("\n");
        printChat(res);
      } catch (err) {
        console.error(`Kesalahan: ${(err as Error).message}`);
      }
    }
    ask();
  }
  rl.close();
}

async function main(): Promise<void> {
  const { flags, command, args } = parseArgv(process.argv.slice(2));
  const json = !!flags.json;
  const url = flagString(flags, "url");
  const timeoutMs = flagNumber(flags, "timeout", 65000);

  if (!command || command === "help" || flags.help) {
    console.log(HELP);
    return;
  }

  const client = new JarvisClient({ baseUrl: url, timeoutMs });
  const emitJson = (data: unknown) => console.log(JSON.stringify(data, null, 2));

  switch (command) {
    case "health": {
      const res = await client.health();
      if (json) return emitJson(res);
      console.log(`✅ ${res.app} v${res.version} aktif di ${client.baseUrl} (${res.time})`);
      return;
    }

    case "ask": {
      const text = args.join(" ").trim();
      if (!text) throw new Error("Tulis pertanyaan. Contoh: jarvis ask \"berapa 12 kali 8\"");
      const res = await client.chat(text);
      if (json) return emitJson(res);
      printChat(res);
      return;
    }

    case "chat": {
      const text = args.join(" ").trim();
      if (!text) {
        await repl(client);
        return;
      }
      const res = await client.chat(text);
      if (json) return emitJson(res);
      printChat(res);
      return;
    }

    case "status": {
      const [systemR, aiR, devicesR, remindersR, weatherR] = await Promise.allSettled([
        client.system(),
        client.aiStatus(false),
        client.devices(),
        client.reminders(),
        client.weather(false),
      ]);
      const data: Record<string, unknown> = {};
      if (systemR.status === "fulfilled") data.system = systemR.value.system;
      if (aiR.status === "fulfilled") data.ai = aiR.value.ai;
      if (devicesR.status === "fulfilled") data.devices = devicesR.value.devices;
      if (remindersR.status === "fulfilled") data.reminders = remindersR.value.reminders;
      if (weatherR.status === "fulfilled") data.weather = weatherR.value.weather;
      if (json) return emitJson(data);
      const h = await client.health().catch(() => null);
      console.log(`JARVIS AI${h ? ` v${h.version}` : ""} — ${client.baseUrl}`);
      console.log("─".repeat(56));
      if (data.ai) {
        const ai = data.ai as Record<string, any>;
        const active = ai.active === "offline" ? "offline (router lokal)" : ai.active;
        const model = ai.active === "ollama" ? ai.ollama?.model : ai.active === "openai" ? ai.openai?.model : "";
        console.log(`AI       : ${active}${model ? " · " + model : ""} (mode ${ai.mode})`);
        console.log(
          `Ollama   : ${ai.ollama?.available ? "tersedia, " + (ai.ollama.models || []).length + " model" : "tidak tersedia"} · ${ai.ollama?.url || "-"}`,
        );
        console.log(`Vision   : ${ai.vision?.available ? ai.vision.model : "belum ada model visual"}`);
      }
      if (data.weather) {
        const w = data.weather as Record<string, any>;
        if (w.ok) {
          console.log(
            `Cuaca    : ${w.icon || ""} ${w.description} ${w.temperature}°C · ${w.city} · lembap ${w.humidity}% · angin ${w.wind} km/jam`,
          );
        } else {
          console.log(`Cuaca    : tidak tersedia (${w.error || "?"})`);
        }
      }
      if (data.system) {
        const s = data.system as Record<string, any>;
        const cpu = s.cpu?.percent != null ? `${Math.round(s.cpu.percent)}%` : "—";
        const ram = s.memory?.percent != null ? `${Math.round(s.memory.percent)}% (${s.memory.used_human}/${s.memory.total_human})` : "—";
        const disk = s.disk?.percent != null ? `${Math.round(s.disk.percent)}%` : "—";
        const temp = s.temperature != null ? `${Number(s.temperature).toFixed(1)}°C` : "—";
        console.log(`Sistem   : ${s.cpu?.cores ?? "—"} inti · CPU ${cpu} · RAM ${ram} · Disk ${disk} · Suhu ${temp}`);
        console.log(`Uptime   : ${s.uptime_human || "—"}${s.battery?.percent != null ? ` · Baterai ${Math.round(s.battery.percent)}%${s.battery.charging ? " ⚡" : ""}` : ""}`);
      }
      if (data.devices) {
        const list = data.devices as Device[];
        const on = list.filter((d) => d.on).length;
        console.log(`Perangkat: ${list.length} terdaftar · ${on} menyala${data.devices ? " · " + (devicesR.status === "fulfilled" ? devicesR.value.source : "") : ""}`);
      }
      if (data.reminders) {
        const pending = (data.reminders as Reminder[]).filter((r) => !r.fired);
        console.log(`Pengingat: ${pending.length} aktif${pending[0] ? ` · berikutnya "${pending[0].text}" ${stampDue(pending[0].due)}` : ""}`);
      }
      return;
    }

    case "devices": {
      const res = await client.devices(!!flags.force);
      if (json) return emitJson(res);
      printDevices(res.devices, res.source);
      if (res.error) console.log(`Peringatan Home Assistant: ${res.error}`);
      return;
    }

    case "on":
    case "off": {
      const target = args.join(" ").trim();
      if (!target) throw new Error(`Contoh: jarvis ${command} lampu ruang tamu`);
      const res = await client.chat(`${command === "on" ? "nyalakan" : "matikan"} ${target}`);
      if (json) return emitJson(res);
      printChat(res);
      return;
    }

    case "set": {
      if (args.length < 2) throw new Error("Contoh: jarvis set lampu tamu 50  atau  jarvis set ac kamar 22");
      const value = args[args.length - 1];
      const target = args.slice(0, -1).join(" ");
      const res = await client.chat(`atur ${target} ${value}`);
      if (json) return emitJson(res);
      printChat(res);
      return;
    }

    case "toggle": {
      const query = args.join(" ").trim();
      const device = await resolveDevice(client, query);
      const res = await client.toggleDevice(device.id);
      if (json) return emitJson(res);
      console.log(`${res.device.on ? "💡" : "🌑"} ${res.device.name}: ${res.device.on ? "MENYALA" : "MATI"}`);
      return;
    }

    case "level": {
      if (args.length < 2) throw new Error("Contoh: jarvis level lampu tamu 60");
      const value = Number(args[args.length - 1]);
      if (!Number.isFinite(value) || value < 0 || value > 100) throw new Error("Tingkat harus angka 0–100.");
      const device = await resolveDevice(client, args.slice(0, -1).join(" "));
      const res = await client.setDevice({ id: device.id, level: value, on: true });
      if (json) return emitJson(res);
      console.log(`✅ ${res.device.name} diatur ke ${value}%.`);
      return;
    }

    case "temp": {
      if (args.length < 2) throw new Error("Contoh: jarvis temp ac kamar 23");
      const value = Number(args[args.length - 1]);
      if (!Number.isFinite(value) || value < 16 || value > 30) throw new Error("Suhu harus angka 16–30.");
      const device = await resolveDevice(client, args.slice(0, -1).join(" "));
      const res = await client.setDevice({ id: device.id, temperature: value });
      if (json) return emitJson(res);
      console.log(`✅ ${res.device.name} diatur ke ${value}°C.`);
      return;
    }

    case "add-device": {
      const name = args.join(" ").trim();
      if (!name) throw new Error("Contoh: jarvis add-device Kipas Kamar --type fan --room Kamar");
      const type = flagString(flags, "type") || "switch";
      const room = flagString(flags, "room") || "";
      const aliasesRaw = flagString(flags, "aliases");
      const aliases = aliasesRaw ? aliasesRaw.split(",").map((s) => s.trim()).filter(Boolean) : undefined;
      const res = await client.addDevice({ name, type, room, aliases });
      if (json) return emitJson(res);
      console.log(`✅ Perangkat "${res.device.name}" ditambahkan (${res.device.id}, ${res.device.type}).`);
      return;
    }

    case "del-device": {
      const query = args.join(" ").trim();
      if (!query) throw new Error("Contoh: jarvis del-device kipas kamar");
      const device = await resolveDevice(client, query);
      const res = await client.removeDevice(device.id);
      if (json) return emitJson(res);
      console.log(`🗑️  Perangkat "${device.name}" dihapus.`);
      return;
    }

    case "remind": {
      const text = args.join(" ").trim();
      if (!text) throw new Error("Contoh: jarvis remind \"minum obat\" --in 15m");
      const due = computeDue(flags);
      const repeat = flagString(flags, "repeat") || "none";
      const res = await client.addReminder({ text, due: due.toISOString(), repeat });
      if (json) return emitJson(res);
      console.log(`⏰ Pengingat dibuat: "${res.reminder.text}" — ${stampDue(res.reminder.due)} (id: ${res.reminder.id}).`);
      return;
    }

    case "reminders": {
      const res = await client.reminders();
      if (json) return emitJson(res);
      printReminders(res.reminders);
      return;
    }

    case "remind-del": {
      const id = args[0];
      if (!id) throw new Error("Contoh: jarvis remind-del <id>");
      const res = await client.removeReminder(id);
      if (json) return emitJson(res);
      console.log(`🗑️  Pengingat ${id} dihapus.`);
      return;
    }

    case "notes": {
      const res = await client.notes();
      if (json) return emitJson(res);
      if (!res.notes.length) {
        console.log("Belum ada catatan.");
        return;
      }
      console.log(`Catatan (${res.notes.length}):`);
      res.notes.forEach((n, i) => {
        console.log(`  ${String(i + 1).padStart(2)}. [${n.id}] ${n.text}  (${stampDue(n.at)})`);
      });
      return;
    }

    case "note": {
      const text = args.join(" ").trim();
      if (!text) throw new Error("Contoh: jarvis note beli susu");
      const res = await client.addNote(text);
      if (json) return emitJson(res);
      console.log(`📝 Tercatat: "${res.note.text}" (id: ${res.note.id}).`);
      return;
    }

    case "note-del": {
      const id = args[0];
      if (!id) throw new Error("Contoh: jarvis note-del <id>");
      const res = await client.removeNote(id);
      if (json) return emitJson(res);
      console.log(`🗑️  Catatan ${id} dihapus.`);
      return;
    }

    case "facts": {
      const res = await client.facts();
      if (json) return emitJson(res);
      if (!res.facts.length) {
        console.log("Belum ada memori tersimpan.");
        return;
      }
      res.facts.forEach((fact, i) => console.log(`  ${String(i + 1).padStart(2)}. ${fact}`));
      return;
    }

    case "remember": {
      const text = args.join(" ").trim();
      if (!text) throw new Error("Contoh: jarvis remember saya suka kopi tubruk");
      const res = await client.addFact(text);
      if (json) return emitJson(res);
      console.log(`🧠 Diingat: "${text}". Total memori: ${res.facts.length}.`);
      return;
    }

    case "forget": {
      const idx = Number(args[0]);
      if (!Number.isInteger(idx) || idx < 1) throw new Error("Contoh: jarvis forget 2 (indeks mulai 1)");
      const res = await client.removeFact(idx - 1);
      if (json) return emitJson(res);
      console.log(`🧠 Memori ke-${idx} dihapus. Tersisa ${res.facts.length}.`);
      return;
    }

    case "history": {
      const limit = Math.max(1, Math.min(500, Math.round(flagNumber(flags, "limit", 20))));
      const res = await client.history(limit);
      if (json) return emitJson(res);
      if (!res.history.length) {
        console.log("Riwayat kosong.");
        return;
      }
      res.history.forEach((h) => {
        const who = h.role === "user" ? "Anda" : "JARVIS";
        console.log(`${who}> ${String(h.text).replace(/\n/g, " ")}`);
      });
      return;
    }

    case "clear": {
      const res = await client.clearHistory();
      if (json) return emitJson(res);
      console.log("🧹 Riwayat percakapan dihapus.");
      return;
    }

    case "weather": {
      const res = await client.weather(!!flags.force);
      if (json) return emitJson(res);
      const w = res.weather;
      if (!w || w.ok === false) {
        console.log(`Cuaca tidak tersedia: ${(w && w.error) || "kesalahan tidak diketahui"}`);
        return;
      }
      console.log(`${w.icon || "🌡️"} ${w.description} di ${w.city}`);
      console.log(`Suhu ${w.temperature}°C (terasa ${w.feels_like}°C) · lembap ${w.humidity}% · angin ${w.wind} km/jam`);
      if (w.min != null && w.max != null) console.log(`Perkiraan ${w.min}–${w.max}°C · peluang hujan ${w.rain_chance}%`);
      if (w.stale) console.log("(data tersimpan; koneksi sedang terganggu)");
      return;
    }

    case "ai-status": {
      const res = await client.aiStatus(!!flags.force);
      if (json) return emitJson(res);
      const ai = res.ai;
      console.log(`Mode    : ${ai.mode}`);
      console.log(`Aktif   : ${ai.active}`);
      console.log(`Ollama  : ${ai.ollama.available ? "tersedia" : "tidak tersedia"} · ${ai.ollama.url} · model ${ai.ollama.model || "—"}`);
      if (ai.ollama.models.length) console.log(`Model   : ${ai.ollama.models.join(", ")}`);
      console.log(`Online  : ${ai.openai.configured ? "terkonfigurasi" : "belum diatur"} · ${ai.openai.model}`);
      console.log(`Vision  : ${ai.vision.available ? ai.vision.model : "belum ada model visual"}`);
      return;
    }

    case "ai-test": {
      const res = await client.aiTest();
      if (json) return emitJson(res);
      const ok = !!res.ok;
      console.log(`${ok ? "✅" : "❌"} ${res.result?.message || (ok ? "AI terhubung." : "AI gagal dihubungi.")}`);
      if (res.result?.reply) console.log(`Jawaban uji: ${res.result.reply}`);
      if (!ok) process.exitCode = 1;
      return;
    }

    case "logs": {
      const limit = Math.max(1, Math.min(500, Math.round(flagNumber(flags, "limit", 20))));
      const res = await client.logs(limit);
      if (json) return emitJson(res);
      res.logs.forEach((l) => {
        const t = /T(\d{2}:\d{2}:\d{2})/.exec(l.at || "");
        console.log(`${t ? t[1] : "--:--:--"} [${l.kind}] ${l.text}`);
      });
      return;
    }

    case "config": {
      const sub = (args[0] || "get").toLowerCase();
      if (sub === "get" || sub === "show") {
        const res = await client.config();
        if (json) return emitJson(res);
        console.log(JSON.stringify(res.config, null, 2));
        return;
      }
      if (sub === "set") {
        const path = args[1];
        const rawValue = args.slice(2).join(" ");
        if (!path || rawValue === "") throw new Error("Contoh: jarvis config set user_name Budi  |  jarvis config set ai.mode offline");
        let value: unknown = rawValue;
        if (/^(true|false)$/i.test(rawValue)) value = rawValue.toLowerCase() === "true";
        else if (/^-?\d+(\.\d+)?$/.test(rawValue)) value = Number(rawValue);
        let patch: Record<string, unknown>;
        const dot = path.indexOf(".");
        if (dot >= 0) {
          patch = { [path.slice(0, dot)]: { [path.slice(dot + 1)]: value } };
        } else {
          patch = { [path]: value };
        }
        const res = await client.updateConfig(patch);
        if (json) return emitJson(res);
        console.log(`✅ Pengaturan disimpan: ${path} = ${JSON.stringify(value)}`);
        return;
      }
      throw new Error("Gunakan: jarvis config [get|set <bagian.kunci> <nilai>]");
    }

    case "vision": {
      const file = args[0];
      if (!file) throw new Error("Contoh: jarvis vision foto.jpg --prompt \"Apa isi gambar ini?\" --describe");
      const { readFile } = await import("node:fs/promises");
      const { extname } = await import("node:path");
      const buf = await readFile(file);
      const ext = extname(file).toLowerCase();
      const mime = ext === ".png" ? "image/png" : ext === ".webp" ? "image/webp" : ext === ".gif" ? "image/gif" : "image/jpeg";
      const dataUrl = `data:${mime};base64,${buf.toString("base64")}`;
      const res = await client.visionAnalyze({
        image: dataUrl,
        session: "cli",
        describe: !!flags.describe,
        prompt: flagString(flags, "prompt") || "",
      });
      if (json) return emitJson(res);
      const r = res.result || {};
      if (r.ok === false) {
        console.log(`Analisis gagal: ${r.error || "?"}`);
        process.exitCode = 1;
        return;
      }
      console.log(r.ai_description || r.description || "Selesai.");
      if (r.ai_description) console.log(`\nLokal: ${r.description}`);
      if (r.ai_error) console.log(`Catatan AI: ${r.ai_error}`);
      if (r.colors?.length) console.log(`Warna dominan: ${r.colors.slice(0, 3).map((c: any) => `${c.hex} (${c.ratio}%)`).join(", ")}`);
      return;
    }

    default:
      throw new Error(`Perintah tidak dikenal: "${command}". Jalankan: node tools/jarvis.ts help`);
  }
}

main().catch((err: unknown) => {
  const message = err instanceof Error ? err.message : String(err);
  const status = err instanceof JarvisApiError ? err.status : 0;
  if (process.argv.includes("--json")) {
    console.log(JSON.stringify({ ok: false, error: message, status }, null, 2));
  } else {
    console.error(`❌ ${message}`);
  }
  process.exitCode = 1;
});
