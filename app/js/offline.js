/* JARVIS AI — mode mandiri (APK / PWA tanpa server).
 * Menyimpan data di localStorage dan menjalankan router perintah lokal di
 * browser, dengan panggilan AI opsional langsung ke Ollama / endpoint online.
 */
(function () {
  "use strict";

  const KEY = "jarvis.v1.";
  const HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
  const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];

  function deepClone(value) {
    return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
  }
  function deepMerge(base, patch) {
    const out = deepClone(base);
    if (!patch || typeof patch !== "object") return out;
    Object.keys(patch).forEach((key) => {
      if (!(key in out)) return;
      if (out[key] && typeof out[key] === "object" && !Array.isArray(out[key]) && patch[key] && typeof patch[key] === "object" && !Array.isArray(patch[key])) {
        out[key] = deepMerge(out[key], patch[key]);
      } else {
        out[key] = deepClone(patch[key]);
      }
    });
    return out;
  }

  const DEFAULT_CONFIG = {
    assistant_name: "JARVIS",
    user_name: "Tuan",
    language: "id",
    timezone: "Asia/Jakarta",
    wake_word: "jarvis",
    voice: { enabled: true, auto_speak: true, rate: 1.0, pitch: 0.9, volume: 1.0, lang: "id-ID" },
    ai: {
      mode: "auto",
      ollama_url: "http://127.0.0.1:11434",
      ollama_model: "",
      ollama_vision_model: "",
      openai_base: "https://api.openai.com/v1",
      openai_key: "",
      openai_model: "gpt-4o-mini",
      temperature: 0.7,
      max_history: 10,
      timeout: 60,
    },
    vision: { enabled: true, ai_describe: false, analyze_interval_ms: 1500, motion_sensitivity: 28 },
    home: { ha_url: "", ha_token: "", demo: true, sync_interval: 30 },
    weather: { city: "Jakarta", lat: -6.2088, lon: 106.8456, units: "metric", cache_minutes: 10 },
    ui: { theme: "arc", reduced_motion: false, show_console: true },
    version: 1,
  };

  const DEMO_DEVICES = [
    { id: "lampu-ruang-tamu", name: "Lampu Ruang Tamu", room: "Ruang Tamu", type: "light", on: false, level: 80, aliases: ["lampu tamu", "lampu utama", "lampu ruang tamu"], source: "demo", available: true },
    { id: "lampu-kamar", name: "Lampu Kamar", room: "Kamar", type: "light", on: false, level: 60, aliases: ["lampu kamar tidur", "lampu tidur"], source: "demo", available: true },
    { id: "lampu-dapur", name: "Lampu Dapur", room: "Dapur", type: "light", on: false, level: 100, aliases: ["lampu masak"], source: "demo", available: true },
    { id: "kipas-angin", name: "Kipas Angin", room: "Ruang Tamu", type: "fan", on: false, level: 50, aliases: ["kipas", "fan"], source: "demo", available: true },
    { id: "ac-kamar", name: "AC Kamar", room: "Kamar", type: "ac", on: false, temperature: 24, aliases: ["ac", "pendingin", "air conditioner"], source: "demo", available: true },
    { id: "tv-ruang-tamu", name: "TV Ruang Tamu", room: "Ruang Tamu", type: "tv", on: false, aliases: ["tv", "televisi"], source: "demo", available: true },
    { id: "colokan-meja", name: "Colokan Meja", room: "Kerja", type: "plug", on: false, aliases: ["colokan", "stopkontak", "power strip"], source: "demo", available: true },
  ];

  const JOKES = [
    "Kenapa programmer suka kopi? Karena tanpa Java, hidup terasa kurang objektif.",
    "Saya bilang ke kamera: 'senyum dong'. Ia tetap diam. Rupanya mode luring.",
    "Kenapa robot tidak pernah panik? Karena semua masalah sudah di-cache.",
  ];

  function read(key, fallback) {
    try {
      const raw = localStorage.getItem(KEY + key);
      if (raw == null) return deepClone(fallback);
      const value = JSON.parse(raw);
      return value == null ? deepClone(fallback) : value;
    } catch (_) {
      return deepClone(fallback);
    }
  }
  function write(key, value) {
    try {
      localStorage.setItem(KEY + key, JSON.stringify(value));
      return true;
    } catch (_) {
      return false;
    }
  }
  function uid() {
    return Math.random().toString(36).slice(2, 12);
  }
  function nowIso() {
    return new Date().toISOString();
  }

  const Offline = {
    configRaw: null,
    state: null,
    haCache: { devices: [], at: 0, error: null },
    weatherCache: null,
    _aiStatus: null,
    _aiStatusAt: 0,

    init() {
      let cfg = read("config", null);
      if (!cfg || typeof cfg !== "object") {
        cfg = deepClone(DEFAULT_CONFIG);
      } else {
        cfg = deepMerge(DEFAULT_CONFIG, cfg);
      }
      this.configRaw = cfg;
      write("config", cfg);
      const seedDevices = read("devices", null);
      this.state = {
        devices: Array.isArray(seedDevices) ? seedDevices : deepClone(DEMO_DEVICES),
        notes: read("notes", []),
        facts: read("facts", []),
        reminders: read("reminders", []),
        history: read("history", []),
        logs: read("logs", []),
        weather: read("weather", null),
      };
      if (!Array.isArray(seedDevices)) write("devices", this.state.devices);
      this.weatherCache = this.state.weather;
      return this;
    },

    /* ------------------------------------------------------------ config */
    publicConfig() {
      const cfg = deepClone(this.configRaw);
      cfg.ai.openai_key_set = !!cfg.ai.openai_key;
      cfg.ai.openai_key = "";
      cfg.home.ha_token_set = !!cfg.home.ha_token;
      cfg.home.ha_token = "";
      return cfg;
    },
    updateConfig(patch) {
      const clean = {};
      if (patch && typeof patch === "object") {
        Object.keys(patch).forEach((section) => {
          if (!(section in DEFAULT_CONFIG)) return;
          const value = patch[section];
          if (value && typeof value === "object" && !Array.isArray(value) && DEFAULT_CONFIG[section] && typeof DEFAULT_CONFIG[section] === "object") {
            clean[section] = {};
            Object.keys(value).forEach((key) => {
              if (!(key in DEFAULT_CONFIG[section])) return;
              if (section === "ai" && key === "openai_key" && (value[key] === "" || value[key] === "********")) return;
              if (section === "home" && key === "ha_token" && (value[key] === "" || value[key] === "********")) return;
              clean[section][key] = value[key];
            });
          } else {
            clean[section] = value;
          }
        });
      }
      let merged = deepMerge(this.configRaw, clean);
      merged = deepMerge(DEFAULT_CONFIG, merged);
      // Validasi ringan
      merged.ai.mode = ["auto", "offline", "ollama", "openai"].includes(merged.ai.mode) ? merged.ai.mode : "auto";
      merged.ai.temperature = Math.max(0, Math.min(1.5, Number(merged.ai.temperature) || 0.7));
      merged.ai.timeout = Math.max(5, Math.min(300, Number(merged.ai.timeout) || 60));
      merged.ai.max_history = Math.max(0, Math.min(40, Number(merged.ai.max_history) || 10));
      merged.vision.motion_sensitivity = Math.max(5, Math.min(80, Number(merged.vision.motion_sensitivity) || 28));
      merged.weather.cache_minutes = Math.max(1, Math.min(120, Number(merged.weather.cache_minutes) || 10));
      this.configRaw = merged;
      write("config", merged);
      this._aiStatus = null;
      return this.publicConfig();
    },
    resetConfig() {
      this.configRaw = deepClone(DEFAULT_CONFIG);
      write("config", this.configRaw);
      return this.publicConfig();
    },

    /* -------------------------------------------------------------- data */
    persist() {
      write("devices", this.state.devices);
      write("notes", this.state.notes);
      write("facts", this.state.facts);
      write("reminders", this.state.reminders);
      write("history", this.state.history);
      write("logs", this.state.logs);
    },
    log(kind, text) {
      this.state.logs.push({ at: nowIso(), kind, text: String(text || "").slice(0, 240) });
      if (this.state.logs.length > 200) this.state.logs = this.state.logs.slice(-200);
      write("logs", this.state.logs);
    },
    history(limit) {
      return this.state.history.slice(-(limit || 80));
    },
    addHistory(entry) {
      this.state.history.push(entry);
      if (this.state.history.length > 200) this.state.history = this.state.history.slice(-200);
      write("history", this.state.history);
      return entry;
    },
    clearHistory() {
      this.state.history = [];
      write("history", []);
      this.log("chat", "Riwayat percakapan dibersihkan");
    },

    notes() {
      return this.state.notes.slice();
    },
    addNote(text) {
      const note = { id: uid(), text: String(text || "").trim().slice(0, 2000), at: nowIso() };
      if (!note.text) throw new Error("Catatan kosong");
      this.state.notes.push(note);
      this.state.notes = this.state.notes.slice(-200);
      write("notes", this.state.notes);
      this.log("catatan", note.text.slice(0, 120));
      return note;
    },
    removeNote(id) {
      const before = this.state.notes.length;
      this.state.notes = this.state.notes.filter((n) => n.id !== id);
      write("notes", this.state.notes);
      return this.state.notes.length !== before;
    },

    facts() {
      return this.state.facts.slice();
    },
    addFact(text) {
      const fact = String(text || "").trim().slice(0, 300);
      if (!fact) throw new Error("Memori kosong");
      if (!this.state.facts.some((x) => x.toLowerCase() === fact.toLowerCase())) this.state.facts.push(fact);
      this.state.facts = this.state.facts.slice(-40);
      write("facts", this.state.facts);
      return this.facts();
    },
    removeFact(index) {
      if (index >= 0 && index < this.state.facts.length) this.state.facts.splice(index, 1);
      write("facts", this.state.facts);
      return this.facts();
    },

    /* ----------------------------------------------------------- devices */
    localDevices() {
      if (!this.configRaw.home.demo) return [];
      return this.state.devices.slice();
    },
    haConfigured() {
      return !!(this.configRaw.home.ha_url && this.configRaw.home.ha_token);
    },
    async syncHA(force) {
      if (!this.haConfigured()) {
        this.haCache = { devices: [], at: Date.now(), error: null };
        return { ok: true, source: "demo", count: this.localDevices().length, error: null };
      }
      const interval = (Number(this.configRaw.home.sync_interval) || 30) * 1000;
      if (!force && this.haCache.devices.length && Date.now() - this.haCache.at < interval) {
        return { ok: true, source: "home_assistant", count: this.haCache.devices.length, error: null };
      }
      const base = String(this.configRaw.home.ha_url).replace(/\/+$/, "");
      try {
        const res = await window.JarvisNet.request("GET", base + "/api/states", {
          headers: { Authorization: "Bearer " + this.configRaw.home.ha_token },
          timeout: 7000,
          raw: true,
        });
        if (res.status < 200 || res.status >= 300 || !Array.isArray(res.data)) throw new Error("HTTP " + res.status);
        const domains = { light: "light", switch: "plug", input_boolean: "switch", fan: "fan", climate: "ac", media_player: "tv" };
        const devices = [];
        res.data.forEach((state) => {
          const entityId = String(state.entity_id || "");
          const domain = entityId.split(".")[0];
          if (!domains[domain]) return;
          const attrs = state.attributes || {};
          const name = attrs.friendly_name || entityId.split(".")[1].replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
          const raw = String(state.state || "off").toLowerCase();
          const on = !["off", "unavailable", "unknown", "idle", "standby"].includes(raw);
          const device = {
            id: entityId,
            entity_id: entityId,
            name,
            room: attrs.area_id || attrs.room || "",
            type: domains[domain],
            source: "home_assistant",
            available: !["unavailable", "unknown"].includes(raw),
            on,
            aliases: [entityId.replace(".", " ").replace(/_/g, " ")],
          };
          if (domain === "light") device.level = typeof attrs.brightness === "number" ? Math.round((attrs.brightness / 255) * 100) : 100;
          if (domain === "fan" && typeof attrs.percentage === "number") device.level = Math.round(attrs.percentage);
          if (domain === "climate") {
            if (typeof attrs.temperature === "number") device.temperature = attrs.temperature;
            device.current_temperature = attrs.current_temperature;
            device.on = !["off", "unavailable", "unknown"].includes(raw);
          }
          devices.push(device);
        });
        this.haCache = { devices, at: Date.now(), error: null };
        return { ok: true, source: "home_assistant", count: devices.length, error: null };
      } catch (err) {
        const message = err && err.message ? err.message : String(err);
        this.haCache.error = message;
        return { ok: false, source: "home_assistant", count: this.haCache.devices.length, error: message };
      }
    },
    devices() {
      if (this.haConfigured() && this.haCache.devices.length) return this.haCache.devices.slice();
      return this.localDevices();
    },
    async toggleDevice(id) {
      const device = this.devices().find((d) => d.id === id || d.entity_id === id);
      if (!device) throw new Error("Perangkat tidak ditemukan");
      return this.setDevice(device, { on: !device.on });
    },
    async setDevice(device, changes) {
      const patch = changes || {};
      if (device.source === "home_assistant" && device.entity_id) {
        const domain = device.entity_id.split(".")[0];
        const isAc = device.type === "ac";
        const svcDomain = isAc ? "climate" : domain === "input_boolean" ? "switch" : domain;
        const base = String(this.configRaw.home.ha_url).replace(/\/+$/, "");
        const headers = { Authorization: "Bearer " + this.configRaw.home.ha_token, "Content-Type": "application/json" };
        const call = async (service, body) => {
          const res = await window.JarvisNet.request("POST", base + "/api/services/" + svcDomain + "/" + service, {
            headers,
            body: JSON.stringify(Object.assign({ entity_id: device.entity_id }, body || {})),
            timeout: 8000,
            raw: true,
          });
          if (res.status < 200 || res.status >= 300) throw new Error("Home Assistant HTTP " + res.status);
        };
        const updated = Object.assign({}, device);
        if (patch.on !== undefined) {
          const on = !!patch.on;
          const body = {};
          if (on && patch.level !== undefined) {
            const level = Math.max(0, Math.min(100, Number(patch.level)));
            if (svcDomain === "light") body.brightness_pct = Math.max(1, level);
            else if (svcDomain === "fan") body.percentage = level;
            if (svcDomain === "light" || svcDomain === "fan") updated.level = level;
          }
          await call(on ? "turn_on" : "turn_off", body);
          updated.on = on;
        } else if (patch.level !== undefined) {
          const level = Math.max(0, Math.min(100, Number(patch.level)));
          if (svcDomain === "light") await call("turn_on", { brightness_pct: Math.max(1, level) });
          else if (svcDomain === "fan") await call("set_percentage", { percentage: level });
          updated.level = level;
          updated.on = true;
        }
        if (patch.temperature !== undefined) {
          const temp = Math.max(16, Math.min(30, Number(patch.temperature)));
          await call("set_temperature", { temperature: temp });
          updated.temperature = temp;
        }
        this.haCache.devices = this.haCache.devices.map((d) => d.id === device.id ? updated : d);
        return updated;
      }
      const local = this.state.devices.find((d) => d.id === device.id);
      if (!local) throw new Error("Perangkat tidak ditemukan");
      if (patch.on !== undefined) local.on = !!patch.on;
      if (patch.level !== undefined) { local.level = Math.max(0, Math.min(100, Number(patch.level))); if (patch.on === undefined) local.on = true; }
      if (patch.temperature !== undefined) local.temperature = Math.max(16, Math.min(30, Number(patch.temperature)));
      local.updated = Date.now();
      write("devices", this.state.devices);
      return Object.assign({}, local);
    },
    addDevice(name, type, room) {
      const clean = String(name || "").trim();
      if (!clean) throw new Error("Nama perangkat wajib diisi");
      const slugBase = clean.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "perangkat";
      let id = slugBase;
      let n = 2;
      while (this.state.devices.some((d) => d.id === id)) id = slugBase + "-" + n++;
      const device = {
        id, name: clean, room: String(room || "").trim(), type: ["light", "fan", "ac", "tv", "plug", "switch"].includes(type) ? type : "switch",
        on: false, level: ["light", "fan"].includes(type) ? 80 : null, temperature: type === "ac" ? 24 : null,
        aliases: [], source: "demo", available: true,
      };
      this.state.devices.push(device);
      write("devices", this.state.devices);
      return device;
    },
    removeDevice(id) {
      const before = this.state.devices.length;
      this.state.devices = this.state.devices.filter((d) => d.id !== id);
      write("devices", this.state.devices);
      return this.state.devices.length !== before;
    },
    devicesSummary() {
      const list = this.devices();
      if (!list.length) return "Belum ada perangkat yang terdaftar.";
      const on = list.filter((d) => d.on);
      let text = `${list.length} perangkat terdaftar: ${on.length} menyala, ${list.length - on.length} mati.`;
      if (on.length) text += " Menyala: " + on.slice(0, 6).map((d) => d.name).join(", ") + ".";
      return text;
    },
    describeDevice(d) {
      if (!d.on) return `${d.name} mati.`;
      if (d.type === "light" && d.level != null) return `${d.name} menyala pada ${d.level}%.`;
      if (d.type === "ac" && d.temperature != null) return `${d.name} menyala pada ${d.temperature}°C.`;
      return `${d.name} menyala.`;
    },

    /* --------------------------------------------------------- reminders */
    reminders(includeFired) {
      const list = this.state.reminders.slice().sort((a, b) => String(a.due).localeCompare(String(b.due)));
      return includeFired === false ? list.filter((r) => !r.fired) : list;
    },
    addReminder(text, due, repeat) {
      const reminder = {
        id: uid(),
        text: String(text || "Pengingat").trim().slice(0, 300) || "Pengingat",
        due: due instanceof Date ? due.toISOString() : String(due),
        created: nowIso(),
        repeat: ["none", "daily", "weekly"].includes(repeat) ? repeat : "none",
        fired: false,
        fired_at: null,
      };
      const time = new Date(reminder.due).getTime();
      if (!Number.isFinite(time)) throw new Error("Waktu pengingat tidak valid");
      this.state.reminders.push(reminder);
      write("reminders", this.state.reminders);
      this.log("pengingat", reminder.text + " @ " + reminder.due);
      return reminder;
    },
    removeReminder(id) {
      const before = this.state.reminders.length;
      this.state.reminders = this.state.reminders.filter((r) => r.id !== id);
      write("reminders", this.state.reminders);
      return this.state.reminders.length !== before;
    },
    checkReminders() {
      const now = new Date();
      const fired = [];
      let changed = false;
      this.state.reminders.forEach((r) => {
        if (r.fired) return;
        const due = new Date(r.due);
        if (!Number.isFinite(due.getTime()) || due > now) return;
        r.fired = true;
        r.fired_at = now.toISOString();
        fired.push(deepClone(r));
        changed = true;
        if (r.repeat === "daily" || r.repeat === "weekly") {
          const next = new Date(due.getTime() + (r.repeat === "daily" ? 86400000 : 604800000));
          while (next <= now) next.setTime(next.getTime() + (r.repeat === "daily" ? 86400000 : 604800000));
          this.state.reminders.push({
            id: uid(), text: r.text, due: next.toISOString(), created: now.toISOString(), repeat: r.repeat, fired: false, fired_at: null, parent: r.id,
          });
        }
      });
      if (changed) {
        write("reminders", this.state.reminders);
        fired.forEach((r) => this.log("pengingat", "Berbunyi: " + r.text));
      }
      return fired;
    },

    /* ------------------------------------------------------------ weather */
    async weather(force) {
      const city = this.configRaw.weather.city || "Jakarta";
      const cache = this.weatherCache || this.state.weather;
      const maxAge = (Number(this.configRaw.weather.cache_minutes) || 10) * 60000;
      if (cache && !force && cache.updated && Date.now() - new Date(cache.updated).getTime() < maxAge) {
        return Object.assign({}, cache, { cached: true, city });
      }
      const lat = Number(this.configRaw.weather.lat);
      const lon = Number(this.configRaw.weather.lon);
      const params = new URLSearchParams({
        latitude: lat.toFixed(4), longitude: lon.toFixed(4),
        current: "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,cloud_cover,wind_speed_10m",
        daily: "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        timezone: "auto", forecast_days: "2",
      });
      try {
        const res = await window.JarvisNet.request("GET", "https://api.open-meteo.com/v1/forecast?" + params.toString(), { timeout: 7000, raw: true });
        if (res.status !== 200 || !res.data || !res.data.current) throw new Error("Cuaca tidak tersedia");
        const cur = res.data.current;
        const daily = res.data.daily || {};
        const info = wmo(Number(cur.weather_code));
        const result = {
          ok: true, city, lat, lon,
          temperature: cur.temperature_2m, feels_like: cur.apparent_temperature,
          humidity: cur.relative_humidity_2m, precipitation: cur.precipitation,
          cloud_cover: cur.cloud_cover, wind: cur.wind_speed_10m, is_day: !!cur.is_day,
          code: cur.weather_code, description: info[0], icon: info[1],
          max: (daily.temperature_2m_max || [null])[0], min: (daily.temperature_2m_min || [null])[0],
          rain_chance: (daily.precipitation_probability_max || [null])[0],
          updated: nowIso(), source: "Open-Meteo", stale: false,
        };
        this.weatherCache = result;
        this.state.weather = result;
        write("weather", result);
        return result;
      } catch (err) {
        if (cache) return Object.assign({}, cache, { cached: true, stale: true, city, error: "Koneksi cuaca gagal: " + (err.message || err) });
        return { ok: false, city, error: "Tidak ada koneksi internet dan belum ada data cuaca tersimpan." };
      }
    },
    async searchCity(q) {
      const params = new URLSearchParams({ name: q, count: 6, language: "id", format: "json" });
      try {
        const res = await window.JarvisNet.request("GET", "https://geocoding-api.open-meteo.com/v1/search?" + params.toString(), { timeout: 7000, raw: true });
        if (res.status !== 200 || !res.data || !Array.isArray(res.data.results)) return [];
        return res.data.results.slice(0, 6).map((r) => ({ name: r.name, country: r.country, admin1: r.admin1, lat: r.latitude, lon: r.longitude, timezone: r.timezone }));
      } catch (_) {
        return [];
      }
    },
    weatherSummary(data) {
      if (!data || !data.ok) return (data && data.error) || "Cuaca tidak tersedia.";
      let text = `${data.icon || "🌡️"} ${data.description} di ${data.city}, suhu ${data.temperature}°C (terasa ${data.feels_like}°C), kelembapan ${data.humidity}%, angin ${data.wind} km/jam`;
      if (data.max != null && data.min != null) text += `, perkiraan ${data.min}–${data.max}°C`;
      if (data.rain_chance != null) text += `, peluang hujan ${data.rain_chance}%`;
      if (data.stale) text += " (data tersimpan)";
      return text + ".";
    },

    /* ------------------------------------------------------------- backup */
    exportData() {
      return {
        ok: true, app: "JARVIS AI", version: "1.0.0", exported_at: nowIso(),
        config: this.publicConfig(), history: this.history(500), notes: this.notes(), facts: this.facts(),
        reminders: this.reminders(), devices: this.localDevices(),
      };
    },
    importData(payload) {
      if (!payload || typeof payload !== "object") throw new Error("Berkas cadangan tidak valid");
      if (payload.config && typeof payload.config === "object") this.updateConfig(payload.config);
      if (Array.isArray(payload.history)) this.state.history = payload.history;
      if (Array.isArray(payload.notes)) this.state.notes = payload.notes;
      if (Array.isArray(payload.facts)) this.state.facts = payload.facts.map(String);
      if (Array.isArray(payload.reminders)) this.state.reminders = payload.reminders;
      if (Array.isArray(payload.devices)) this.state.devices = payload.devices;
      this.persist();
      return { ok: true };
    },
  };

  function wmo(code) {
    const map = {
      0: ["Cerah", "☀️"], 1: ["Cerah berawan", "🌤️"], 2: ["Berawan sebagian", "⛅"], 3: ["Berawan", "☁️"],
      45: ["Berkabut", "🌫️"], 48: ["Kabut beku", "🌫️"], 51: ["Gerimis ringan", "🌦️"], 53: ["Gerimis", "🌦️"],
      55: ["Gerimis lebat", "🌧️"], 56: ["Gerimis beku", "🌧️"], 57: ["Gerimis beku lebat", "🌧️"],
      61: ["Hujan ringan", "🌦️"], 63: ["Hujan", "🌧️"], 65: ["Hujan lebat", "🌧️"], 66: ["Hujan beku", "🌧️"],
      67: ["Hujan beku lebat", "🌧️"], 71: ["Salju ringan", "🌨️"], 73: ["Salju", "🌨️"], 75: ["Salju lebat", "❄️"],
      77: ["Butiran salju", "🌨️"], 80: ["Hujan lokal", "🌦️"], 81: ["Hujan lokal lebat", "🌧️"], 82: ["Hujan sangat lebat", "⛈️"],
      85: ["Hujan salju", "🌨️"], 86: ["Hujan salju lebat", "❄️"], 95: ["Badai petir", "⛈️"], 96: ["Badai petir + es", "⛈️"], 99: ["Badai petir hebat + es", "⛈️"],
    };
    return map[code] || ["Cuaca kode " + code, "🌡️"];
  }

  /* =================================================================== BRAIN */
  function norm(text) {
    return String(text || "").toLowerCase().trim().replace(/[^\p{L}\p{N}\s+\-*/%^().,:=?%°]/gu, " ").replace(/\s+/g, " ").trim();
  }
  function strip(value) {
    return String(value || "").toLowerCase().replace(/_/g, " ").replace(/-/g, " ").replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
  }
  function timeGreeting(d) {
    const h = d.getHours();
    if (h < 11) return "Selamat pagi";
    if (h < 15) return "Selamat siang";
    if (h < 18) return "Selamat sore";
    return "Selamat malam";
  }
  function clockText(d) {
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  function dateText(d) {
    return `${HARI[d.getDay()]}, ${d.getDate()} ${BULAN[d.getMonth()]} ${d.getFullYear()}`;
  }
  function formatNum(n) {
    if (!Number.isFinite(n)) return "—";
    if (Number.isInteger(n)) return n.toLocaleString("id-ID");
    return n.toLocaleString("id-ID", { maximumFractionDigits: 4 });
  }
  function formatDue(value) {
    const d = new Date(value);
    if (!Number.isFinite(d.getTime())) return String(value);
    const now = new Date();
    const sameDay = d.toDateString() === now.toDateString();
    const tomorrow = new Date(now.getTime() + 86400000);
    const isTomorrow = d.toDateString() === tomorrow.toDateString();
    if (sameDay) return `pukul ${clockText(d)}`;
    if (isTomorrow) return `besok pukul ${clockText(d)}`;
    return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()} ${clockText(d)}`;
  }

  function mathEval(expression) {
    const s = String(expression).replace(/\s+/g, "").toLowerCase();
    let i = 0;
    function expr() {
      let v = term();
      while (s[i] === "+" || s[i] === "-") {
        const op = s[i++];
        const r = term();
        v = op === "+" ? v + r : v - r;
      }
      return v;
    }
    function term() {
      let v = power();
      while (s[i] === "*" || s[i] === "/" || s[i] === "%") {
        const op = s[i++];
        const r = power();
        if ((op === "/" || op === "%") && r === 0) throw new Error("Pembagian nol");
        v = op === "*" ? v * r : op === "/" ? v / r : v % r;
      }
      return v;
    }
    function power() {
      const v = unary();
      if (s[i] === "^") {
        i++;
        const e = power();
        if (Math.abs(e) > 1000) throw new Error("Pangkat terlalu besar");
        const out = Math.pow(v, e);
        if (!Number.isFinite(out) || Math.abs(out) > 1e15) throw new Error("Hasil terlalu besar");
        return out;
      }
      return v;
    }
    function unary() {
      if (s[i] === "-") { i++; return -unary(); }
      if (s[i] === "+") { i++; return unary(); }
      return primary();
    }
    function primary() {
      if (s[i] === "(") {
        i++;
        const v = expr();
        if (s[i] !== ")") throw new Error("Kurung tidak cocok");
        i++;
        return v;
      }
      const fnMatch = /^(sqrt|abs|sin|cos|tan|log10|log|ln|round|floor|ceil)\(/.exec(s.slice(i));
      if (fnMatch) {
        const name = fnMatch[1];
        i += name.length + 1;
        const args = [expr()];
        while (s[i] === ",") { i++; args.push(expr()); }
        if (s[i] !== ")") throw new Error("Kurung tidak cocok");
        i++;
        const funcs = { sqrt: Math.sqrt, abs: Math.abs, sin: Math.sin, cos: Math.cos, tan: Math.tan, log10: Math.log10, log: Math.log10, ln: Math.log, round: Math.round, floor: Math.floor, ceil: Math.ceil };
        return funcs[name](...args);
      }
      const numMatch = /^\d+(?:\.\d+)?/.exec(s.slice(i));
      if (!numMatch) throw new Error("Ekspresi tidak valid");
      i += numMatch[0].length;
      return Number(numMatch[0]);
    }
    const value = expr();
    if (i !== s.length) throw new Error("Ekspresi tidak valid");
    if (!Number.isFinite(value) || Math.abs(value) > 1e15) throw new Error("Hasil terlalu besar");
    return value;
  }

  function extractMath(low) {
    const pct = /(\d+(?:[.,]\d+)?)\s*%\s*dari\s*(\d+(?:[.,]\d+)?)/.exec(low);
    if (pct) return `(${pct[1].replace(",", ".")}/100)*${pct[2].replace(",", ".")}`;
    let text = low
      .replace(/\b(berapa|hitung|hasil(?: dari)?|kalkulator|calculate|what is|adalah|itu|ya)\b/g, " ")
      .replace(/dikali|kali|x|×/g, "*")
      .replace(/dibagi|bagi|÷/g, "/")
      .replace(/ditambah|tambah|plus/g, "+")
      .replace(/dikurangi|kurang|minus/g, "-")
      .replace(/pangkat|\^/g, "**")
      .replace(/koma|,/g, ".")
      .replace(/\bakar(?: dari)?\b/g, "sqrt")
      .replace(/\bsqrt\s*(\d+(?:\.\d+)?)/g, "sqrt($1)")
      .replace(/\*\*/g, "^")
      .replace(/[?=]/g, " ")
      .replace(/[^0-9+\-*/%^(). a-z]/g, " ")
      .replace(/\s+/g, " ").trim();
    if (!text || !/\d/.test(text)) return null;
    if (!/[+\-*/%^]|sqrt|sin|cos|tan|log|ln/.test(text)) return null;
    if (!/^[0-9+\-*/%^(). a-z]+$/.test(text)) return null;
    return text;
  }

  function stripGreeting(low) {
    const patterns = [
      /^(selamat pagi|selamat siang|selamat sore|selamat malam|good morning|good evening)\b[\s,!.-]*(.*)$/,
      /^(halo|hallo|hai|hi|hey|hello)\b[\s,!.-]*(.*)$/,
      /^(apa kabar|bagaimana kabarmu|gimana kabar)\b[\s,!?.-]*(.*)$/,
    ];
    for (const p of patterns) {
      const m = p.exec(low);
      if (m) return { rest: (m[2] || "").trim() };
    }
    return null;
  }

  function deviceTypeFilter(text) {
    const types = new Set();
    if (/\b(lampu|light)\b/.test(text)) types.add("light");
    if (/\b(kipas|fan)\b/.test(text)) types.add("fan");
    if (/\b(ac|pendingin|climate)\b/.test(text)) types.add("ac");
    if (/\b(tv|televisi|media)\b/.test(text)) types.add("tv");
    if (/\b(colokan|stopkontak|switch|plug)\b/.test(text)) { types.add("plug"); types.add("switch"); }
    return types;
  }

  const STOP_WORDS = new Set(["nyalakan", "hidupkan", "onkan", "turn", "on", "matikan", "padamkan", "offkan", "off", "atur", "set", "ubah", "jadikan", "jadi", "ke", "menjadi", "semua", "seluruh", "yang", "di", "dalam", "tolong", "dong", "ya", "please", "the", "perangkat", "rumah", "untuk", "saya", "aku", "all"]);

  function resolveDevices(query) {
    const raw = strip(query);
    if (!raw) return [];
    let devices = Offline.devices();
    if (!devices.length) return [];
    const wantsAll = /\b(semua|seluruh|all)\b/.test(raw);
    const typeFilter = deviceTypeFilter(raw);
    let candidates = devices;
    if (typeFilter.size) {
      candidates = devices.filter((d) => typeFilter.has(d.type));
    }
    if (!candidates.length) return [];
    if (wantsAll) return candidates;
    const tokens = raw.split(" ").filter((t) => t.length > 1 && !STOP_WORDS.has(t));
    if (!tokens.length && typeFilter.size) return candidates;
    const scored = [];
    candidates.forEach((d) => {
      const hay = strip([d.name, d.room, d.type, (d.aliases || []).join(" "), d.entity_id || ""].join(" "));
      const words = hay.split(" ").filter((w) => w.length >= 3);
      let score = 0;
      let matched = false;
      tokens.forEach((token) => {
        if (hay.includes(token)) {
          score += 4;
          matched = true;
          return;
        }
        // Hanya toleransi salah ketik ringan; kata yang jauh berbeda tidak
        // boleh mengendalikan perangkat lain.
        let best = 0;
        words.forEach((w) => {
          let common = 0;
          for (let i = 0; i < Math.min(token.length, w.length); i++) if (token[i] === w[i]) common++;
          const ratio = common / Math.max(token.length, w.length);
          if (ratio > best) best = ratio;
        });
        if (best >= 0.72) {
          score += best * 4;
          matched = true;
        }
      });
      if (!matched) return;
      if (tokens.length && hay.includes(tokens.join(" "))) score += 6;
      if (typeFilter.size && typeFilter.has(d.type)) score += 2;
      scored.push({ d, score });
    });
    scored.sort((a, b) => b.score - a.score);
    if (!scored.length || scored[0].score < 1.5) return [];
    const best = scored.filter((x) => x.score >= scored[0].score - 0.75).map((x) => x.d);
    if (typeFilter.size && tokens.length <= 1) return best;
    return best.slice(0, 1);
  }

  function parseReminder(low, repeat) {
    const now = new Date();
    const rel = /(?:(?:dalam|setelah|in)\s+)?(\d+)\s*(detik|menit|jam|seconds?|secs?|minutes?|mins?|hours?|hrs?)\b/.exec(low);
    if (rel) {
      const amount = Number(rel[1]);
      const unit = rel[2];
      let ms = 60000;
      if (unit.startsWith("detik") || unit.startsWith("sec")) ms = 1000;
      else if (unit.startsWith("jam") || unit.startsWith("hour") || unit.startsWith("hr")) ms = 3600000;
      const due = new Date(now.getTime() + amount * ms);
      let message = low.slice(rel.index + rel[0].length).replace(/^\s*(?:lagi|untuk|buat|agar|supaya|to|for)\b\s*/i, "").replace(/^[\s,.-]+|[\s,.-]+$/g, "");
      return { due, message: message || "Pengingat", repeat };
    }
    const abs = /(?:jam|pukul|at)?\s*(\d{1,2})[:.](\d{2})/.exec(low);
    if (abs) {
      const hour = Number(abs[1]);
      const minute = Number(abs[2]);
      if (hour > 23 || minute > 59) return null;
      const due = new Date(now);
      due.setHours(hour, minute, 0, 0);
      if (/\bbesok\b|\btomorrow\b/.test(low)) due.setDate(due.getDate() + 1);
      else if (due <= now) due.setDate(due.getDate() + 1);
      let message = low.slice(abs.index + abs[0].length).replace(/^\s*(?:besok|tomorrow|untuk|buat|agar|supaya|to|for)\b\s*/i, "").replace(/^[\s,.-]+|[\s,.-]+$/g, "");
      return { due, message: message || "Pengingat", repeat };
    }
    if (/\bbesok\b|\btomorrow\b/.test(low)) {
      const due = new Date(now);
      due.setDate(due.getDate() + 1);
      due.setHours(8, 0, 0, 0);
      let message = low.replace(/\b(ingatkan|pengingat|alarm|saya|aku|besok|tomorrow|untuk|buat)\b/g, " ").replace(/\s+/g, " ").trim();
      return { due, message: message || "Pengingat", repeat };
    }
    return null;
  }

  const OfflineBrain = {
    aiStatus: { mode: "auto", active: "offline", ollama: { available: false, models: [], model: null, error: null }, openai: { configured: false, model: "" }, vision: { available: false, model: null } },

    async getAIStatus(force) {
      const cfg = Offline.configRaw;
      const now = Date.now();
      if (!force && Offline._aiStatus && now - Offline._aiStatusAt < 15000) return Offline._aiStatus;
      const mode = cfg.ai.mode || "auto";
      let models = [];
      let available = false;
      let error = null;
      if (mode !== "offline" && cfg.ai.ollama_url) {
        try {
          const res = await window.JarvisNet.request("GET", String(cfg.ai.ollama_url).replace(/\/+$/, "") + "/api/tags", { timeout: 2500, raw: true });
          if (res.status === 200 && res.data && Array.isArray(res.data.models)) {
            available = true;
            models = res.data.models.map((m) => m.name || m.model).filter(Boolean);
          } else {
            error = "HTTP " + res.status;
          }
        } catch (err) {
          error = err && err.message ? err.message : String(err);
        }
      }
      const pick = () => {
        if (!models.length) return null;
        const configured = String(cfg.ai.ollama_model || "").trim();
        if (configured) {
          const exact = models.find((m) => m === configured || m.split(":")[0] === configured);
          if (exact) return exact;
        }
        const visionHints = ["llava", "vision", "qwen2.5vl", "qwen2.5-vl", "minicpm-v", "moondream", "bakllava"];
        for (const hint of ["qwen", "llama", "mistral", "gemma", "phi", "deepseek"]) {
          const found = models.find((m) => m.toLowerCase().includes(hint) && !visionHints.some((v) => m.toLowerCase().includes(v)));
          if (found) return found;
        }
        return models.find((m) => !visionHints.some((v) => m.toLowerCase().includes(v))) || models[0];
      };
      const chosen = pick();
      const visionModels = models.filter((m) => ["llava", "vision", "qwen2.5vl", "qwen2.5-vl", "minicpm-v", "moondream"].some((v) => m.toLowerCase().includes(v)));
      const visionModel = cfg.ai.ollama_vision_model || visionModels[0] || (this.openaiConfigured() ? cfg.ai.openai_model : null);
      const openaiOk = this.openaiConfigured();
      let active = "offline";
      if (mode === "ollama" && available && chosen) active = "ollama";
      else if (mode === "openai" && openaiOk) active = "openai";
      else if (mode === "auto") active = available && chosen ? "ollama" : (openaiOk ? "openai" : "offline");
      const status = {
        mode, active,
        ollama: { available, url: cfg.ai.ollama_url, models, model: chosen, error },
        openai: { configured: openaiOk, base: cfg.ai.openai_base, model: cfg.ai.openai_model },
        vision: { available: !!visionModel, model: visionModel || null },
        checked_at: now,
      };
      this.aiStatus = status;
      Offline._aiStatus = status;
      Offline._aiStatusAt = now;
      return status;
    },
    openaiConfigured() {
      const c = Offline.configRaw.ai;
      return !!(c.openai_key && c.openai_base && c.openai_model);
    },

    async callAI(text) {
      const cfg = Offline.configRaw;
      const status = await this.getAIStatus(false);
      if (status.active === "offline") return null;
      const history = Offline.history(Number(cfg.ai.max_history) || 10)
        .filter((h) => h.text && (h.role === "user" || h.role === "assistant"))
        .map((h) => ({ role: h.role, content: h.text }));
      const messages = history.length && history[history.length - 1].content === text ? history : history.concat([{ role: "user", content: text }]);
      const now = new Date();
      const system = [
        "Kamu adalah JARVIS, asisten AI pribadi berbahasa Indonesia yang tenang, cerdas, dan efisien.",
        `Panggil pengguna dengan sebutan '${cfg.user_name || "Tuan"}'. Jawab ringkas kecuali diminta detail.`,
        `Waktu lokal: ${dateText(now)} pukul ${clockText(now)}.`,
        "Kamu berjalan lokal di perangkat. Jangan mengaku bisa mengakses internet, kamera, atau perangkat rumah kecuali disebutkan.",
        "Perintah perangkat dan pengingat ditangani router lokal. Jangan mengarang status sistem, cuaca, atau perangkat.",
      ];
      if (Offline.state.facts.length) system.push("Hal yang diingat: " + Offline.state.facts.slice(0, 12).join("; ") + ".");
      system.push("Status rumah: " + Offline.devicesSummary());
      const prepared = [{ role: "system", content: system.join("\n") }, ...messages];
      const timeout = (Number(cfg.ai.timeout) || 60) * 1000;
      try {
        if (status.active === "ollama") {
          const base = String(cfg.ai.ollama_url).replace(/\/+$/, "");
          const res = await window.JarvisNet.request("POST", base + "/api/chat", {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model: status.ollama.model, messages: prepared, stream: false, options: { temperature: Number(cfg.ai.temperature) || 0.7, num_predict: 700 } }),
            timeout, raw: true,
          });
          if (res.status !== 200) throw new Error((res.data && res.data.error) || "Ollama HTTP " + res.status);
          const answer = (res.data && res.data.message && res.data.message.content) || (res.data && res.data.response) || "";
          if (!answer.trim()) throw new Error("Ollama mengembalikan jawaban kosong");
          return { reply: answer.trim(), source: "ollama", model: status.ollama.model };
        }
        if (status.active === "openai") {
          const base = String(cfg.ai.openai_base).replace(/\/+$/, "");
          const res = await window.JarvisNet.request("POST", base + "/chat/completions", {
            headers: { "Content-Type": "application/json", Authorization: "Bearer " + cfg.ai.openai_key },
            body: JSON.stringify({ model: cfg.ai.openai_model, messages: prepared, temperature: Number(cfg.ai.temperature) || 0.7, max_tokens: 700 }),
            timeout, raw: true,
          });
          if (res.status !== 200) throw new Error((res.data && res.data.error && res.data.error.message) || "API HTTP " + res.status);
          const answer = res.data && res.data.choices && res.data.choices[0] && res.data.choices[0].message && res.data.choices[0].message.content;
          if (!answer || !answer.trim()) throw new Error("API mengembalikan jawaban kosong");
          return { reply: answer.trim(), source: "openai", model: cfg.ai.openai_model };
        }
      } catch (err) {
        return { error: (err && err.message) || String(err) };
      }
      return null;
    },

    async describeImage(base64, prompt) {
      const cfg = Offline.configRaw;
      const status = await this.getAIStatus(false);
      if (!status.vision.available) return { ok: false, error: "Belum ada model visual." };
      const model = status.vision.model;
      const q = prompt || "Jelaskan isi gambar ini secara singkat dalam bahasa Indonesia. Sebutkan objek utama dan situasi. Jangan mengarang.";
      try {
        if (status.active === "ollama" || (status.ollama.models || []).includes(model)) {
          const base = String(cfg.ai.ollama_url).replace(/\/+$/, "");
          const res = await window.JarvisNet.request("POST", base + "/api/generate", {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model, prompt: q, images: [base64], stream: false, options: { temperature: 0.2, num_predict: 350 } }),
            timeout: (Number(cfg.ai.timeout) || 60) * 1000, raw: true,
          });
          if (res.status !== 200) throw new Error((res.data && res.data.error) || "HTTP " + res.status);
          const text = (res.data && res.data.response) || "";
          if (!text.trim()) throw new Error("Model visual tidak memberi jawaban");
          return { ok: true, text: text.trim(), model, provider: "ollama" };
        }
        if (status.openai.configured) {
          const base = String(cfg.ai.openai_base).replace(/\/+$/, "");
          const res = await window.JarvisNet.request("POST", base + "/chat/completions", {
            headers: { "Content-Type": "application/json", Authorization: "Bearer " + cfg.ai.openai_key },
            body: JSON.stringify({ model: cfg.ai.openai_model, messages: [{ role: "user", content: [{ type: "text", text: q }, { type: "image_url", image_url: { url: "data:image/jpeg;base64," + base64 } }] }], max_tokens: 350 }),
            timeout: (Number(cfg.ai.timeout) || 60) * 1000, raw: true,
          });
          if (res.status !== 200) throw new Error("API HTTP " + res.status);
          const text = res.data && res.data.choices && res.data.choices[0] && res.data.choices[0].message && res.data.choices[0].message.content;
          if (!text || !text.trim()) throw new Error("Model visual tidak memberi jawaban");
          return { ok: true, text: text.trim(), model: cfg.ai.openai_model, provider: "openai" };
        }
      } catch (err) {
        return { ok: false, error: (err && err.message) || String(err) };
      }
      return { ok: false, error: "Model visual tidak tersedia." };
    },

    async chat(rawText, ctx) {
      const cfg = Offline.configRaw;
      const raw = String(rawText || "").trim();
      if (!raw) return { reply: "Saya siap. Silakan ucapkan atau ketik perintah, Tuan.", intent: "empty", source: "offline", actions: [] };
      const wake = (cfg.wake_word || "jarvis").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const wakeRe = new RegExp("^(?:hey|hai|ok|oke|halo)?\\s*" + wake + "\\b[\\s,.:!-]*", "i");
      const cleaned = wakeRe.test(raw) ? raw.replace(wakeRe, "").trim() : raw;
      Offline.addHistory({ id: uid(), role: "user", text: cleaned || raw, at: nowIso(), source: "user", intent: "" });
      let result = cleaned ? await this.route(cleaned, ctx || {}) : this.greeting();
      if (result && result.weatherIntent) {
        const weather = await Offline.weather();
        result = {
          reply: Offline.weatherSummary(weather),
          intent: "weather",
          source: "offline",
          actions: [{ type: "weather" }],
          data: weather,
        };
      }
      if (!result) result = await this.aiOrFallback(cleaned, ctx || {});
      result.actions = result.actions || [];
      Offline.addHistory({ id: uid(), role: "assistant", text: result.reply || "", at: nowIso(), source: result.source || "offline", intent: result.intent || "" });
      Offline.log("chat", (cleaned || raw).slice(0, 160) + " → " + (result.intent || ""));
      return result;
    },

    greeting() {
      const d = new Date();
      return {
        reply: `${timeGreeting(d)}, ${Offline.configRaw.user_name || "Tuan"}. Sekarang ${dateText(d)} pukul ${clockText(d)}. Ada yang bisa saya bantu?`,
        intent: "greeting", source: "offline", actions: [{ type: "ui", tab: "hud" }],
      };
    },

    async route(text, ctx) {
      const low = norm(text);
      const g = stripGreeting(low);
      let query = low;
      if (g) {
        if (!g.rest) return this.greeting(); // "halo" / "selamat pagi" saja
        // "halo jarvis nyalakan lampu" → lanjut ke sisa kalimat
        query = norm(g.rest.replace(new RegExp("^(?:hey|hai|ok|oke)?\\s*" + (Offline.configRaw.wake_word || "jarvis").replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b[\\s,.:!-]*", "i"), ""));
        if (!query) return null;
      }
      const handlers = [
        this.reminder, this.notes, this.memory, this.vision, this.smarthome,
        this.system, this.weather, this.math, this.time, this.identity,
        this.capabilities, this.thanks, this.goodbye, this.joke, this.affirmation,
      ];
      for (const handler of handlers) {
        const result = await handler.call(this, query, ctx);
        if (result) return result;
      }
      return null;
    },

    thanks(low) {
      if (!/\b(terima kasih|makasih|thanks|thank you|tq)\b/.test(low)) return null;
      return { reply: `Sama-sama, ${Offline.configRaw.user_name || "Tuan"}. Senang bisa membantu.`, intent: "thanks", source: "offline" };
    },
    goodbye(low) {
      if (!/\b(selamat tinggal|sampai jumpa|goodbye|bye|tidur dulu)\b/.test(low)) return null;
      return { reply: `Sampai jumpa, ${Offline.configRaw.user_name || "Tuan"}. Saya tetap siaga di sini.`, intent: "goodbye", source: "offline" };
    },
    affirmation(low) {
      if (!["oke", "ok", "siap", "baik", "baiklah", "yes", "ya", "mantap"].includes(low)) return null;
      return { reply: "Baik, Tuan. Saya menunggu perintah berikutnya.", intent: "affirmation", source: "offline" };
    },
    joke(low) {
      if (!/\b(lelucon|lucu|joke|bercanda|guyon)\b/.test(low)) return null;
      return { reply: JOKES[Math.floor(Math.random() * JOKES.length)], intent: "joke", source: "offline" };
    },
    identity(low) {
      if (!/\b(siapa kamu|kamu siapa|siapa dirimu|nama kamu|apa itu jarvis|kamu manusia|kamu robot|kamu ai)\b/.test(low)) return null;
      return {
        reply: `Saya ${Offline.configRaw.assistant_name || "JARVIS"}, asisten pribadi yang berjalan lokal di perangkat Anda. Saya bisa mengobrol, mengingatkan, memantau sistem, melihat lewat kamera, dan mengendalikan perangkat rumah.`,
        intent: "identity", source: "offline", actions: [{ type: "ui", tab: "hud" }],
      };
    },
    capabilities(low) {
      if (!/\b(apa yang bisa|bisa apa|kemampuan|fitur|bantuan|help|perintah|command|cara pakai)\b/.test(low)) return null;
      return {
        reply: "Saya bisa membantu dengan jam dan tanggal, hitung matematika, catatan, pengingat, memori nama Anda, status perangkat, cuaca, kamera dan analisis gambar, serta menyalakan atau mematikan perangkat rumah. Contoh: 'ingatkan saya 10 menit lagi minum', 'nyalakan lampu ruang tamu', 'berapa 12 kali 8', atau 'lihat sekitar'.",
        intent: "capabilities", source: "offline", actions: [{ type: "ui", tab: "hud" }],
      };
    },
    time(low) {
      if (!/\b(jam berapa|pukul berapa|tanggal berapa|hari apa|sekarang jam|what time)\b/.test(low)) return null;
      const d = new Date();
      return { reply: `Sekarang pukul ${clockText(d)}, ${dateText(d)}.`, intent: "time", source: "offline", actions: [{ type: "clock" }] };
    },
    weather(low) {
      if (!/\b(cuaca|prakiraan|hujan|suhu di|temperature|weather)\b/.test(low)) return null;
      return { weatherIntent: true, intent: "weather", source: "offline" };
    },
    system(low, ctx) {
      if (!/\b(status sistem|cpu|ram|memori|baterai|battery|penyimpanan|disk|suhu perangkat|suhu cpu|system)\b/.test(low)) return null;
      const sys = (ctx && ctx.system) || {};
      const cores = (sys.cpu && sys.cpu.cores) || sys.cores || navigator.hardwareConcurrency || null;
      const cpuPercent = sys.cpu && sys.cpu.percent != null ? sys.cpu.percent : (sys.cpuPercent != null ? sys.cpuPercent : null);
      const memPercent = sys.memory && sys.memory.percent != null ? sys.memory.percent : null;
      const memText = sys.memory && sys.memory.total_human ? sys.memory.total_human : (sys.memoryGB ? `${sys.memoryGB} GB` : (navigator.deviceMemory ? `${navigator.deviceMemory} GB` : null));
      const diskPercent = sys.disk && sys.disk.percent != null ? sys.disk.percent : null;
      const diskFree = sys.disk && sys.disk.free_human ? sys.disk.free_human : null;
      const temp = sys.temperature != null ? Number(sys.temperature) : null;
      const battery = sys.battery;
      const parts = [];
      if (cores) parts.push(`${cores} inti CPU`);
      if (cpuPercent != null) parts.push(`CPU ${Math.round(Number(cpuPercent))}%`);
      if (memPercent != null) parts.push(`RAM ${Math.round(Number(memPercent))}%${memText ? ` dari ${memText}` : ""}`);
      else if (memText) parts.push(`RAM ${memText}`);
      if (diskPercent != null) parts.push(`penyimpanan ${Math.round(Number(diskPercent))}%${diskFree ? ` (${diskFree} tersisa)` : ""}`);
      if (battery && battery.percent != null) parts.push(`baterai ${Math.round(Number(battery.percent))}%${battery.charging ? " (mengisi daya)" : ""}`);
      if (temp != null) parts.push(`suhu perangkat ${temp.toFixed(1)}°C`);
      if (!parts.length) parts.push("metrik sistem belum tersedia di browser ini");
      return { reply: "Status perangkat: " + parts.join(", ") + ".", intent: "system", source: "offline", actions: [{ type: "system" }] };
    },

    math(low) {
      const hasKeyword = /\b(berapa|hitung|hasil|kalkulator|calculate|what is|akar|sqrt|pangkat|dikali|dibagi|ditambah|dikurangi)\b/.test(low);
      if (!hasKeyword && !/\d\s*[+\-*/x×÷%^]\s*\d/.test(low)) return null;
      const expression = extractMath(low);
      if (!expression) return null;
      try {
        const value = mathEval(expression);
        return { reply: `Hasilnya ${formatNum(value)}.`, intent: "math", source: "offline", data: { expression, result: value } };
      } catch (_) {
        return { reply: "Ekspresi matematikanya belum bisa saya baca. Coba tulis seperti: 12 * 8 atau akar 144.", intent: "math_error", source: "offline" };
      }
    },

    reminder(low) {
      if (!/\b(ingatkan|pengingat|alarm|remind|reminder)\b/.test(low)) return null;
      if (/\b(hapus|batalkan|clear)\b/.test(low)) {
        const pending = Offline.reminders(false);
        if (!pending.length) return { reply: "Tidak ada pengingat yang bisa dihapus.", intent: "reminder_remove", source: "offline" };
        const num = /(\d+)/.exec(low);
        let target = pending[0];
        if (num) {
          const idx = Number(num[1]) - 1;
          if (idx >= 0 && idx < pending.length) target = pending[idx];
        }
        Offline.removeReminder(target.id);
        return { reply: `Pengingat '${target.text}' dihapus.`, intent: "reminder_remove", source: "offline", actions: [{ type: "reminders" }] };
      }
      if (/\b(apa|daftar|lihat|tampilkan|status)\b/.test(low) && !/\b(dalam|setelah|jam|pukul|\d+)\b/.test(low)) {
        const pending = Offline.reminders(false);
        if (!pending.length) return { reply: "Tidak ada pengingat aktif, Tuan.", intent: "reminder_list", source: "offline" };
        const lines = pending.slice(0, 8).map((r, i) => `${i + 1}. ${r.text} — ${formatDue(r.due)}`);
        return { reply: "Pengingat aktif: " + lines.join("; ") + ".", intent: "reminder_list", source: "offline", actions: [{ type: "reminders" }] };
      }
      const repeat = /\b(setiap hari|tiap hari|daily)\b/.test(low) ? "daily" : /\b(setiap minggu|tiap minggu|weekly)\b/.test(low) ? "weekly" : "none";
      const parsed = parseReminder(low, repeat);
      if (!parsed) return { reply: "Kapan saya harus mengingatkan? Contoh: 'ingatkan saya 10 menit lagi untuk minum' atau 'alarm jam 07:00 besok'.", intent: "reminder_help", source: "offline" };
      const reminder = Offline.addReminder(parsed.message, parsed.due, repeat);
      return {
        reply: `Baik, ${Offline.configRaw.user_name || "Tuan"}. Saya ingatkan ${formatDue(reminder.due)} untuk ${reminder.text}.`,
        intent: "reminder_add", source: "offline", data: { reminder }, actions: [{ type: "reminders" }, { type: "toast", text: "Pengingat dibuat" }],
      };
    },

    notes(low) {
      if (/\b(hapus|delete)\b/.test(low) && /catat/.test(low)) {
        const items = Offline.notes();
        const num = /(\d+)/.exec(low);
        if (num && items.length) {
          const idx = Number(num[1]) - 1;
          if (idx >= 0 && idx < items.length) {
            const removed = items[idx];
            Offline.removeNote(removed.id);
            return { reply: `Catatan '${removed.text}' dihapus.`, intent: "note_remove", source: "offline", actions: [{ type: "notes" }] };
          }
        }
        return { reply: "Sebutkan nomor catatan yang ingin dihapus.", intent: "note_remove", source: "offline" };
      }
      if (/\b(apa|lihat|tampilkan|daftar|semua)\b/.test(low) && /catat/.test(low)) {
        const items = Offline.notes();
        if (!items.length) return { reply: "Belum ada catatan tersimpan.", intent: "note_list", source: "offline" };
        const lines = items.slice(-10).map((n, i) => `${i + 1}. ${n.text}`);
        return { reply: "Catatan Anda: " + lines.join("; ") + ".", intent: "note_list", source: "offline", actions: [{ type: "notes" }] };
      }
      const m = /^(?:tolong\s+)?(?:catat|catatan|simpan catatan|note)\b[\s:,-]*(.+)$/.exec(low);
      if (!m) return null;
      const text = m[1].trim().replace(/[ .]+$/, "");
      if (!text) return { reply: "Apa yang ingin dicatat?", intent: "note_help", source: "offline" };
      Offline.addNote(text);
      return { reply: `Tercatat: ${text}.`, intent: "note_add", source: "offline", actions: [{ type: "notes" }] };
    },

    memory(low) {
      const nameMatch = /\b(?:nama saya|panggil saya|my name is)\s+(?:adalah\s+)?([a-z0-9 .'-]{2,48})/.exec(low);
      if (nameMatch) {
        const name = nameMatch[1].replace(/[ .'-]+$/g, "").replace(/\b\w/g, (c) => c.toUpperCase());
        if (name) {
          Offline.updateConfig({ user_name: name });
          Offline.addFact("Nama pengguna: " + name);
          return { reply: `Baik, saya akan memanggil Anda ${name}.`, intent: "memory_name", source: "offline", actions: [{ type: "config" }] };
        }
      }
      if (/\b(siapa nama saya|nama saya siapa)\b/.test(low)) return { reply: `Anda adalah ${Offline.configRaw.user_name || "Tuan"}.`, intent: "memory_name_query", source: "offline" };
      if (/\b(apa yang kamu ingat|memori|ingatanmu|what do you remember)\b/.test(low)) {
        const facts = Offline.facts();
        return { reply: facts.length ? "Yang saya ingat: " + facts.slice(-10).join("; ") + "." : "Belum ada hal khusus yang saya ingat.", intent: "memory_list", source: "offline" };
      }
      const add = /^(?:tolong\s+)?(?:ingat|ingatlah|remember)\b(?:\s+bahwa)?[\s:,-]*(.+)$/.exec(low);
      if (add && !/\b(ingatkan|pengingat)\b/.test(low)) {
        const fact = add[1].trim().replace(/[ .]+$/, "");
        if (fact) {
          Offline.addFact(fact);
          return { reply: `Baik, saya ingat: ${fact}.`, intent: "memory_add", source: "offline" };
        }
      }
      const del = /^(?:lupakan|lupa|forget)\b(?:\s+bahwa)?[\s:,-]*(.+)$/.exec(low);
      if (del) {
        const needle = del[1].trim().toLowerCase();
        const idx = Offline.facts().findIndex((f) => f.toLowerCase().includes(needle));
        if (idx >= 0) { Offline.removeFact(idx); return { reply: "Sudah saya lupakan.", intent: "memory_remove", source: "offline" }; }
        return { reply: "Saya tidak menemukan memori itu.", intent: "memory_remove", source: "offline" };
      }
      return null;
    },

    vision(low) {
      if (/\b(matikan|tutup|stop)\b.*\b(kamera|camera|vision)\b/.test(low)) return { reply: "Kamera saya matikan.", intent: "vision_stop", source: "offline", actions: [{ type: "camera", action: "stop" }] };
      if (/\b(aktifkan|buka|nyalakan|start)\b.*\b(kamera|camera|vision)\b/.test(low)) return { reply: "Kamera aktif. Saya siap melihat, Tuan.", intent: "vision_start", source: "offline", actions: [{ type: "camera", action: "start" }] };
      if (/\b(foto|snapshot|potret|capture)\b/.test(low)) return { reply: "Saya mengambil gambar dari kamera.", intent: "vision_snapshot", source: "offline", actions: [{ type: "camera", action: "snapshot" }] };
      if (/\b(lihat sekitar|apa yang kamu lihat|apa yang terlihat|pindai|scan|analisis gambar|deskripsikan|lihat kamera)\b/.test(low)) return { reply: "Saya sedang memindai pandangan kamera. Hasilnya akan muncul sebentar lagi.", intent: "vision_analyze", source: "offline", actions: [{ type: "camera", action: "analyze" }] };
      if (/\bkamera\b/.test(low)) return { reply: "Membuka panel kamera.", intent: "vision_open", source: "offline", actions: [{ type: "ui", tab: "vision" }] };
      return null;
    },

    async smarthome(low) {
      if (/\b(status rumah|daftar perangkat|perangkat apa|device apa|rumah saya)\b/.test(low)) {
        const list = Offline.devices();
        if (!list.length) return { reply: "Belum ada perangkat terdaftar. Buka tab Rumah untuk menambahkan.", intent: "home_status", source: "offline", actions: [{ type: "ui", tab: "home" }] };
        return { reply: Offline.devicesSummary(), intent: "home_status", source: "offline", actions: [{ type: "devices" }] };
      }
      const onM = /\b(?:nyalakan|hidupkan|onkan|turn on|switch on)\b\s*(.*)$/.exec(low);
      const offM = /\b(?:matikan|padamkan|offkan|turn off|switch off)\b\s*(.*)$/.exec(low);
      const setM = /\b(?:atur|set|ubah|jadikan)\b\s*(.+?)\s*(?:ke|jadi|menjadi|pada)?\s*(\d{1,3})\s*(%|derajat|c)?\b/.exec(low);
      if (!onM && !offM && !setM) return null;
      if (await Offline.haConfigured()) await Offline.syncHA(false);
      if (setM) {
        const devices = resolveDevices(setM[1]);
        if (!devices.length) return this.deviceNotFound(setM[1]);
        const value = Number(setM[2]);
        try {
          const results = [];
          for (const d of devices) {
            results.push(d.type === "ac" ? await Offline.setDevice(d, { temperature: value }) : await Offline.setDevice(d, { level: value, on: true }));
          }
          return {
            reply: devices[0].type === "ac" ? `AC diatur ke ${value}°C.` : `${devices[0].name} diatur ke ${value}%.`,
            intent: "home_set", source: "offline", actions: [{ type: "devices" }], data: { devices: results },
          };
        } catch (err) {
          return { reply: `Gagal mengatur perangkat: ${err.message || err}`, intent: "home_error", source: "offline", actions: [{ type: "devices" }] };
        }
      }
      const on = !!onM;
      const target = (onM || offM)[1];
      if (!target.trim()) return { reply: "Perangkat mana yang ingin dinyalakan atau dimatikan?", intent: "home_help", source: "offline", actions: [{ type: "ui", tab: "home" }] };
      const devices = resolveDevices(target);
      if (!devices.length) return this.deviceNotFound(target);
      try {
        const results = [];
        for (const d of devices) results.push(await Offline.setDevice(d, { on }));
        let reply;
        if (results.length === 1) reply = Offline.describeDevice(results[0]);
        else reply = `${results.length} perangkat ${on ? "dinyalakan" : "dimatikan"}: ${results.map((d) => d.name).join(", ")}.`;
        return { reply, intent: on ? "home_on" : "home_off", source: "offline", actions: [{ type: "devices" }], data: { devices: results } };
      } catch (err) {
        return { reply: `Gagal mengendalikan perangkat: ${err.message || err}`, intent: "home_error", source: "offline", actions: [{ type: "devices" }] };
      }
    },
    deviceNotFound(target) {
      const names = Offline.devices().slice(0, 8).map((d) => d.name).join(", ") || "belum ada";
      return { reply: `Saya tidak menemukan perangkat '${target.replace(/\b(nyalakan|matikan|hidupkan|padamkan|semua)\b/g, "").trim()}'. Yang tersedia: ${names}.`, intent: "home_not_found", source: "offline", actions: [{ type: "ui", tab: "home" }] };
    },

    async aiOrFallback(text) {
      const cfg = Offline.configRaw;
      const status = await this.getAIStatus(false);
      if (status.active !== "offline") {
        const result = await this.callAI(text);
        if (result && result.reply) return { reply: result.reply, intent: "ai_chat", source: result.source, data: { model: result.model } };
        if (result && result.error) {
          return { reply: `Model AI sedang tidak bisa dihubungi, jadi saya beralih ke mode luring. Teknis: ${String(result.error).slice(0, 160)}. Saya tetap bisa menjalankan perintah dasar seperti jam, hitung, catatan, pengingat, sistem, cuaca, kamera, dan perangkat rumah.`, intent: "ai_error", source: "offline", data: { error: result.error } };
        }
      }
      if (cfg.ai.mode === "offline") return { reply: "Mode luring aktif. Saya bisa membantu dengan jam, hitung, catatan, pengingat, status perangkat, cuaca, kamera, dan perangkat rumah. Coba: 'berapa 12 kali 8' atau 'ingatkan saya 10 menit lagi minum'.", intent: "offline_fallback", source: "offline" };
      return { reply: "Saya belum menemukan perintah yang cocok, dan belum ada model AI lokal yang aktif. Anda bisa mengaktifkan Ollama di Pengaturan, atau mencoba perintah seperti 'jam berapa', 'catat beli susu', 'nyalakan lampu', atau 'lihat sekitar'.", intent: "offline_fallback", source: "offline" };
    },
  };

  window.JarvisOffline = Offline;
  window.JarvisOfflineBrain = OfflineBrain;
})();
