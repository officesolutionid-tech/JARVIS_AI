/* JARVIS AI — orkestrator antarmuka: data, chat, suara, kamera, rumah, pengaturan. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const Hud = window.JarvisHUD;
  const Vision = window.JarvisVisionAPI;
  const Voice = window.JarvisVoiceAPI;
  const HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
  const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
  const TYPE_ICON = { light: "💡", fan: "🌀", ac: "❄️", tv: "📺", plug: "🔌", switch: "🎛️" };
  const TYPE_LABEL = { light: "Lampu", fan: "Kipas", ac: "AC", tv: "TV", plug: "Colokan", switch: "Saklar" };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }
  function pad2(n) {
    return String(n).padStart(2, "0");
  }
  function clockText(d) {
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }
  function dateText(d) {
    return `${HARI[d.getDay()]}, ${d.getDate()} ${BULAN[d.getMonth()]} ${d.getFullYear()}`;
  }
  function localTimeStamp(d) {
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds());
  }
  function greetingForHour(d) {
    const h = d.getHours();
    if (h < 11) return "Selamat pagi";
    if (h < 15) return "Selamat siang";
    if (h < 18) return "Selamat sore";
    return "Selamat malam";
  }
  function fmtDue(value) {
    const d = new Date(value);
    if (!Number.isFinite(d.getTime())) return String(value || "—");
    const now = new Date();
    const tomorrow = new Date(now.getTime() + 86400000);
    if (d.toDateString() === now.toDateString()) return "pukul " + clockText(d);
    if (d.toDateString() === tomorrow.toDateString()) return "besok pukul " + clockText(d);
    return `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)} ${clockText(d)}`;
  }
  function fmtLogTime(value) {
    const s = String(value || "");
    const m = /T(\d{2}:\d{2}:\d{2})/.exec(s);
    if (m) return m[1];
    const d = new Date(s);
    return Number.isFinite(d.getTime()) ? localTimeStamp(d) : "--:--:--";
  }
  function clamp(n, lo, hi) {
    return Math.max(lo, Math.min(hi, n));
  }
  function numOrNull(v) {
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }
  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
  function lsGet(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  }
  function lsSet(key, value) {
    try { localStorage.setItem(key, value); } catch (_) {}
  }
  function lsRemove(key) {
    try { localStorage.removeItem(key); } catch (_) {}
  }

  const App = {
    standalone: false,
    native: false,
    nativeInfo: null,
    cfg: null,
    state: null,
    ai: null,
    system: null,
    weather: null,
    devices: [],
    homeSource: "demo",
    homeError: null,
    reminders: [],
    notes: [],
    facts: [],
    history: [],
    logs: [],
    consoleEntries: [],
    eventSeq: 0,
    thinking: false,
    chatBusy: false,
    orbState: "",
    _resumeWakeAfterSpeak: false,
    batteryCache: null,
    batteryAt: 0,
    bootAt: Date.now(),
    timers: [],
    online: true,

    /* ================================================================ boot */
    async boot() {
      const bootEl = $("boot");
      const logEl = $("bootLog");
      const lines = [];
      const log = (line) => {
        lines.push(line);
        if (logEl) logEl.textContent = lines.join("\n");
      };
      bindStatic();
      const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      log("> JARVIS core 1.0.0");
      log("> Memuat modul HUD, suara, kamera…");
      Hud.init({ reducedMotion: reduced });
      Vision.init({
        onError: (msg) => toast(msg, "error"),
        onSnapshot: (info) => {
          addConsoleLine("vision", `Snapshot ${info.width}×${info.height}`);
          toast("Snapshot diambil. Tekan Analisis untuk memproses.", "good");
        },
        onAnalysis: (result) => {
          const summary = result.ai_description || result.description || "Analisis selesai";
          addConsoleLine("vision", summary.slice(0, 150));
          toast(result.ai_description ? "Analisis AI selesai" : "Analisis kamera selesai", "good");
        },
      });
      Voice.init({
        onState: handleVoiceState,
        onResult: handleVoiceResult,
        onError: (msg) => toast(msg, "error"),
        onPartial: (text) => {
          if (Voice.listening && text) $("orbSub").textContent = text.slice(0, 90);
        },
      });
      try {
        log("> Mendeteksi server & mode…");
        await initCore(log);
      } catch (err) {
        console.error(err);
        log("> Kesalahan: " + ((err && err.message) || err));
        toast("Gagal memuat sebagian data: " + ((err && err.message) || err), "error");
      }
      tickClock();
      log("> Siap.");
      await delay(reduced ? 80 : 420);
      if (bootEl) {
        bootEl.classList.add("done");
        setTimeout(() => { bootEl.style.display = "none"; }, 850);
      }
      const appEl = $("app");
      if (appEl) appEl.classList.remove("is-hidden");
      try {
        const wanted = new URLSearchParams(window.location.search).get("tab");
        if (wanted && ["hud", "vision", "chat", "home"].includes(wanted)) setTab(wanted);
      } catch (_) {}
      if ("serviceWorker" in navigator && /^https?:$/.test(window.location.protocol)) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
    },

    /* ============================================================ init core */
    async initCore(log) {
      App.native = !!(window.JarvisNative);
      if (App.native && typeof window.JarvisNative.deviceInfo === "function") {
        try {
          const raw = window.JarvisNative.deviceInfo();
          App.nativeInfo = typeof raw === "string" ? JSON.parse(raw) : raw;
        } catch (_) { App.nativeInfo = null; }
      }
      const serverOk = await window.JarvisAPI.detect();
      App.standalone = !serverOk;
      log(serverOk ? "> Server lokal terdeteksi." : (App.native ? "> Mode APK mandiri aktif." : "> Mode mandiri (tanpa server) aktif."));
      if (serverOk) await loadServerState(log);
      else await loadOfflineState(log);
      updateNetBadge();
      updateAIBadge();
      startTimers();
    },

    async loadServerState(log) {
      const s = await window.JarvisAPI.state();
      App.state = s;
      applyConfig(s.config);
      App.ai = s.ai || null;
      App.system = s.system || null;
      App.weather = s.weather || null;
      App.devices = Array.isArray(s.devices) ? s.devices : [];
      App.homeSource = (s.home && s.home.source) || "demo";
      App.homeError = (s.home && s.home.error) || null;
      App.reminders = Array.isArray(s.reminders) ? s.reminders : [];
      App.notes = Array.isArray(s.notes) ? s.notes : [];
      App.facts = Array.isArray(s.facts) ? s.facts : [];
      App.history = Array.isArray(s.history) ? s.history : [];
      App.logs = Array.isArray(s.logs) ? s.logs : [];
      const events = Array.isArray(s.events) ? s.events : [];
      App.eventSeq = events.reduce((m, e) => Math.max(m, Number(e && e.seq) || 0), 0);

      renderSystem();
      renderDevices();
      renderReminders();
      renderNotes();
      renderFacts();
      renderConsole(App.logs.map((entry) => ({ t: fmtLogTime(entry.at), kind: entry.kind || "sistem", text: entry.text || "" })));
      renderMessages(App.history);
      if (App.weather) renderWeather();
      else { $("weatherDesc").textContent = "Memuat cuaca…"; }

      log("> Data lokal dimuat.");
      refreshAIStatus(false).catch(() => {});
      refreshWeather(false).catch(() => {});
    },

    async loadOfflineState(log) {
      const O = window.JarvisOffline;
      O.init();
      applyConfig(O.publicConfig());
      App.logs = Array.isArray(O.state.logs) ? O.state.logs.slice(-60) : [];
      App.history = O.history(80);
      App.notes = O.notes();
      App.facts = O.facts();
      App.reminders = O.reminders();
      App.devices = O.devices();
      App.homeSource = O.haConfigured() && O.haCache.devices.length ? "home_assistant" : "demo";
      App.homeError = O.haCache.error;
      await refreshOfflineBattery();
      App.system = buildOfflineSystem();
      renderSystem();
      renderDevices();
      renderReminders();
      renderNotes();
      renderFacts();
      renderConsole(App.logs.map((entry) => ({ t: fmtLogTime(entry.at), kind: entry.kind || "sistem", text: entry.text || "" })));
      renderMessages(App.history);
      log("> Penyimpanan lokal (localStorage) siap.");
      window.JarvisOfflineBrain.getAIStatus(false).then((st) => {
        App.ai = st;
        updateAIBadge();
      }).catch(() => {});
      refreshWeather(false).catch(() => {});
      refreshDevices(false).catch(() => {});
    },

    /* ============================================================ timers */
    startTimers() {
      App.timers.forEach((id) => clearInterval(id));
      App.timers = [];
      const every = (ms, fn) => {
        const id = setInterval(() => {
          try {
            const out = fn();
            if (out && typeof out.catch === "function") out.catch(() => {});
          } catch (_) {}
        }, ms);
        App.timers.push(id);
      };
      every(1000, tickClock);
      if (App.standalone) {
        every(1000, offlineReminderTick);
        every(5000, async () => {
          await refreshOfflineBattery();
          App.system = buildOfflineSystem();
          renderSystem();
        });
        every(30000, () => refreshDevices(false));
      } else {
        every(1500, pollEvents);
        every(4000, async () => {
          const res = await window.JarvisAPI.system();
          if (res && res.system) {
            App.system = res.system;
            renderSystem();
          }
        });
        every(30000, () => refreshDevices(false));
        every(60000, () => refreshAIStatus(false));
        every(600000, () => refreshWeather(false));
      }
    },

    /* ============================================================ helpers */
  };

  /* ============================================================== config */
  function applyConfig(cfg) {
    if (!cfg) return;
    App.cfg = cfg;
    window.__jarvisConfig = cfg;
    const ui = cfg.ui || {};
    const reduced = !!ui.reduced_motion;
    document.body.classList.toggle("reduced-motion", reduced);
    Hud.setReducedMotion(reduced);
    const consoleCard = $("consoleCard");
    if (consoleCard) consoleCard.classList.toggle("is-hidden", ui.show_console === false);

    const name = cfg.assistant_name || "JARVIS";
    if ($("orbName")) $("orbName").textContent = name;
    document.title = name + " AI";
    if ($("input")) $("input").placeholder = `Ketik perintah untuk ${name}…`;

    const stored = lsGet("jarvis.ui.speak");
    if ($("ttsToggle")) {
      $("ttsToggle").checked = stored == null ? cfg.voice?.auto_speak !== false : stored === "1";
    }
    if (cfg.voice && cfg.voice.enabled === false && Voice.speaking) Voice.stopSpeaking();
    Vision.updateConfig(cfg);
    const wakeLabel = $("wakeToggle") && $("wakeToggle").closest("label");
    if (wakeLabel) wakeLabel.title = `Mode bangun: ucapkan "${cfg.wake_word || "jarvis"}" diikuti perintah`;
  }

  function updateNetBadge() {
    const badge = $("netBadge");
    if (!badge) return;
    const label = badge.querySelector("b");
    badge.classList.remove("good", "warn", "off");
    if (App.standalone) {
      badge.classList.add("good");
      label.textContent = App.native ? "APK · LOKAL" : "MANDIRI";
      badge.title = App.native ? "Berjalan mandiri di APK Android tanpa server" : "Berjalan mandiri di browser tanpa server (localStorage)";
    } else {
      badge.classList.add("good");
      label.textContent = "SERVER LOKAL";
      badge.title = "Terhubung ke server JARVIS lokal (Python)";
    }
    if (App.online === false) {
      badge.classList.remove("good");
      badge.classList.add("warn");
      label.textContent = (App.standalone ? "MANDIRI" : "SERVER") + " · OFFLINE";
      badge.title = "Perangkat sedang tidak terhubung ke internet";
    }
  }

  function updateAIBadge() {
    const badge = $("aiBadge");
    if (!badge) return;
    const ai = App.ai || {};
    const active = ai.active || "offline";
    const label = badge.querySelector("b");
    badge.classList.toggle("ai-on", active !== "offline");
    const model = active === "ollama" ? ai.ollama?.model : active === "openai" ? ai.openai?.model : "";
    label.textContent = active === "ollama" ? "OLLAMA" : active === "openai" ? "API AI" : "LURING";
    badge.title = active === "offline"
      ? "Router perintah lokal aktif; belum ada model AI yang terhubung"
      : `AI aktif: ${active}${model ? " · " + model : ""}`;
    const sub = $("chatSub");
    if (sub) {
      if (active === "offline") sub.textContent = App.standalone ? "Mandiri · Router lokal" : "Server lokal · Router offline";
      else sub.textContent = `${active === "ollama" ? "Ollama" : "API"}${model ? " " + model : ""} · Hybrid`;
    }
  }

  async function refreshAIStatus(force) {
    try {
      if (App.standalone) {
        App.ai = await window.JarvisOfflineBrain.getAIStatus(!!force);
      } else {
        const res = await window.JarvisAPI.aiStatus(!!force);
        if (res && res.ai) App.ai = res.ai;
      }
      updateAIBadge();
    } catch (_) { /* biarkan status terakhir */ }
  }

  async function reloadConfig() {
    if (App.standalone) {
      applyConfig(window.JarvisOffline.publicConfig());
      App.facts = window.JarvisOffline.facts();
      renderFacts();
    } else {
      const res = await window.JarvisAPI.config();
      if (res && res.config) applyConfig(res.config);
    }
  }

  /* ============================================================== clock */
  function tickClock() {
    const d = new Date();
    if ($("clock")) $("clock").textContent = localTimeStamp(d);
    if ($("date")) $("date").textContent = dateText(d);
    if ($("hudTime")) $("hudTime").textContent = clockText(d);
  }

  /* ============================================================= system */
  function setMeter(barId, valId, pct, label) {
    const bar = $(barId);
    const val = $(valId);
    if (bar) {
      bar.classList.remove("warm", "hot");
      if (pct == null) {
        bar.style.width = "0%";
      } else {
        bar.style.width = clamp(pct, 0, 100) + "%";
        if (pct >= 88) bar.classList.add("hot");
        else if (pct >= 70) bar.classList.add("warm");
      }
    }
    if (val) val.textContent = label;
  }

  function renderSystem() {
    const s = App.system;
    if (!s) return;
    const cpu = numOrNull(s.cpu && s.cpu.percent);
    const ram = numOrNull(s.memory && s.memory.percent);
    const disk = numOrNull(s.disk && s.disk.percent);
    const temp = numOrNull(s.temperature);
    setMeter("barCpu", "valCpu", cpu, cpu == null ? "--%" : Math.round(cpu) + "%");
    setMeter("barRam", "valRam", ram, ram == null ? "--%" : Math.round(ram) + "%");
    setMeter("barDisk", "valDisk", disk, disk == null ? "--%" : Math.round(disk) + "%");
    setMeter("barTemp", "valTemp", temp == null ? null : clamp(temp, 0, 100), temp == null ? "—" : temp.toFixed(1) + "°C");

    const host = s.host || {};
    if ($("sysHost")) {
      const hostText = [host.name, host.system].filter(Boolean).join(" · ") || "lokal";
      $("sysHost").textContent = hostText;
      $("sysHost").title = [host.name, host.release, host.machine].filter(Boolean).join(" · ");
    }
    if ($("valUptime")) $("valUptime").textContent = s.uptime_human || "—";
    if ($("valCores")) $("valCores").textContent = s.cpu && s.cpu.cores != null ? String(s.cpu.cores) : "—";
    const bat = s.battery;
    if ($("valBattery")) {
      $("valBattery").textContent = bat && bat.percent != null
        ? `${Math.round(bat.percent)}%${bat.charging ? " ⚡" : ""}`
        : "—";
    }
    const net = s.network || {};
    if ($("valNet")) {
      $("valNet").textContent = net.rx_rate_human != null || net.tx_rate_human != null
        ? `↓${net.rx_rate_human || "0 B/s"} ↑${net.tx_rate_human || "0 B/s"}`
        : (net.online === false ? "offline" : "—");
    }
    if ($("hudCpu")) $("hudCpu").textContent = "CPU " + (cpu == null ? "--%" : Math.round(cpu) + "%");
    if ($("hudRam")) $("hudRam").textContent = "RAM " + (ram == null ? "--%" : Math.round(ram) + "%");
    if ($("hudTemp")) $("hudTemp").textContent = "SUHU " + (temp == null ? "--°C" : temp.toFixed(1) + "°C");
    if ($("hudUptime")) $("hudUptime").textContent = "UPTIME " + (s.uptime_human || "—");

    const bb = $("batteryBadge");
    if (bb) {
      const b = bb.querySelector("b");
      if (bat && bat.percent != null) {
        bb.classList.remove("is-hidden");
        b.textContent = `BATERAI ${Math.round(bat.percent)}%${bat.charging ? " ⚡" : ""}`;
        bb.classList.toggle("good", !!bat.charging);
        bb.classList.toggle("warn", !bat.charging && bat.percent <= 20);
      } else {
        bb.classList.add("is-hidden");
      }
    }
  }

  function buildOfflineSystem() {
    const info = App.nativeInfo || {};
    const cores = navigator.hardwareConcurrency || null;
    const memGB = navigator.deviceMemory || null;
    const upSec = Math.max(1, Math.round((Date.now() - App.bootAt) / 1000));
    const uptime = upSec < 60 ? `${upSec} detik` : upSec < 3600 ? `${Math.floor(upSec / 60)} menit` : `${Math.floor(upSec / 3600)} jam ${Math.floor((upSec % 3600) / 60)} menit`;
    return {
      host: {
        name: info.model || (App.native ? "Android WebView" : (navigator.platform || "Browser")),
        system: info.manufacturer ? `${info.manufacturer} · Android ${info.android || ""}`.trim() : (App.native ? "Android" : "Browser"),
        release: info.android ? "Android " + info.android : (navigator.userAgent || "").slice(0, 60),
        machine: info.model || (cores ? cores + " inti" : ""),
      },
      cpu: { percent: null, cores, load: [] },
      memory: { percent: null, total_human: memGB ? `${memGB} GB` : "—", used_human: "—" },
      disk: { percent: null, total_human: "—", free_human: "—" },
      battery: App.batteryCache,
      temperature: null,
      uptime: upSec,
      uptime_human: uptime,
      network: { online: navigator.onLine !== false, rx_rate_human: null, tx_rate_human: null },
    };
  }

  async function refreshOfflineBattery() {
    if (App.native && typeof window.JarvisNative.battery === "function") {
      if (App.batteryCache && Date.now() - App.batteryAt < 20000) return;
      try {
        const raw = window.JarvisNative.battery();
        const data = typeof raw === "string" ? JSON.parse(raw) : raw;
        if (data && data.percent != null) {
          App.batteryCache = data;
          App.batteryAt = Date.now();
          return;
        }
      } catch (_) {}
    }
    if (typeof navigator.getBattery === "function") {
      try {
        const b = await navigator.getBattery();
        App.batteryCache = {
          percent: Math.round(b.level * 100),
          charging: !!b.charging,
          status: b.charging ? "CHARGING" : "DISCHARGING",
          temperature: null,
          source: "browser",
        };
        App.batteryAt = Date.now();
      } catch (_) {}
    }
  }

  /* ============================================================ weather */
  async function refreshWeather(force) {
    try {
      let data;
      if (App.standalone) {
        data = await window.JarvisOffline.weather(!!force);
      } else {
        const res = await window.JarvisAPI.weather(!!force);
        data = res && res.weather;
      }
      if (data) {
        App.weather = data;
        renderWeather();
      }
    } catch (err) {
      if ($("weatherDesc")) $("weatherDesc").textContent = (err && err.message) || "Cuaca tidak tersedia";
    }
  }

  function renderWeather() {
    const w = App.weather;
    const city = (w && w.city) || App.cfg?.weather?.city || "—";
    if ($("weatherCity")) $("weatherCity").textContent = city;
    if ($("hudCity")) $("hudCity").textContent = city;
    if (!w || w.ok === false) {
      if ($("weatherIcon")) $("weatherIcon").textContent = "🌡️";
      if ($("weatherTemp")) $("weatherTemp").textContent = "--°C";
      if ($("weatherDesc")) $("weatherDesc").textContent = (w && w.error) || "Belum ada data cuaca.";
      if ($("weatherMeta")) $("weatherMeta").textContent = "Aktifkan koneksi internet untuk memperbarui cuaca.";
      if ($("hudWeather")) $("hudWeather").textContent = "--";
      return;
    }
    if ($("weatherIcon")) $("weatherIcon").textContent = w.icon || "🌡️";
    if ($("weatherTemp")) $("weatherTemp").textContent = (w.temperature != null ? Math.round(Number(w.temperature)) : "--") + "°C";
    if ($("weatherDesc")) $("weatherDesc").textContent = w.description || "Cuaca";
    const parts = [];
    if (w.feels_like != null) parts.push(`Terasa ${Math.round(Number(w.feels_like))}°C`);
    if (w.humidity != null) parts.push(`Lembap ${Math.round(Number(w.humidity))}%`);
    if (w.wind != null) parts.push(`Angin ${Math.round(Number(w.wind))} km/jam`);
    if (w.min != null && w.max != null) parts.push(`Suhu ${Math.round(Number(w.min))}–${Math.round(Number(w.max))}°C`);
    if (w.rain_chance != null) parts.push(`Peluang hujan ${Math.round(Number(w.rain_chance))}%`);
    if (w.stale) parts.push("data tersimpan");
    if ($("weatherMeta")) $("weatherMeta").textContent = parts.join(" · ") || "—";
    if ($("hudWeather")) $("hudWeather").textContent = `${w.icon || ""} ${w.temperature != null ? Math.round(Number(w.temperature)) + "°C" : "--"}`.trim();
  }

  /* ============================================================ devices */
  async function refreshDevices(force) {
    if (App.standalone) {
      const O = window.JarvisOffline;
      if (O.haConfigured()) {
        await O.syncHA(!!force);
        App.homeSource = O.haCache.devices.length ? "home_assistant" : "demo";
        App.homeError = O.haCache.error || null;
      } else {
        App.homeSource = "demo";
        App.homeError = null;
      }
      App.devices = O.devices();
      renderDevices();
      return;
    }
    try {
      const res = await window.JarvisAPI.devices(!!force);
      if (res) {
        App.devices = Array.isArray(res.devices) ? res.devices : App.devices;
        App.homeSource = res.source || "demo";
        App.homeError = res.error || null;
        renderDevices();
      }
    } catch (_) {}
  }

  function renderDevices() {
    const box = $("deviceList");
    if (!box) return;
    box.textContent = "";
    if ($("homeSource")) {
      $("homeSource").textContent = App.homeSource === "home_assistant" ? "Home Assistant" : "demo";
      $("homeSource").title = App.homeError ? "Kesalahan HA: " + App.homeError : "Sumber perangkat";
    }
    if (!App.devices.length) {
      box.appendChild(el("div", "device-empty", App.homeError
        ? "Tidak bisa memuat Home Assistant: " + App.homeError
        : "Belum ada perangkat. Tambahkan perangkat demo di bawah."));
      return;
    }
    App.devices.forEach((device) => {
      const item = el("div", "device-item" + (device.on ? " on" : ""));
      const icon = el("div", "device-icon");
      icon.textContent = TYPE_ICON[device.type] || "🔌";
      item.appendChild(icon);

      const info = el("div", "device-info");
      info.appendChild(el("b", "", device.name || device.id || "Perangkat"));
      const subParts = [];
      if (device.room) subParts.push(device.room);
      subParts.push(TYPE_LABEL[device.type] || device.type || "Perangkat");
      if (device.available === false) subParts.push("tidak tersedia");
      info.appendChild(el("small", "", subParts.join(" · ")));
      item.appendChild(info);

      const controls = el("div", "device-controls");
      if (device.type === "light" || device.type === "fan") {
        const slider = el("input", "slider");
        slider.type = "range";
        slider.min = "0";
        slider.max = "100";
        slider.step = "5";
        slider.value = String(device.level == null ? 100 : device.level);
        slider.title = "Atur tingkat";
        slider.setAttribute("aria-label", "Tingkat " + (device.name || "perangkat"));
        slider.addEventListener("change", () => {
          setDevice(device, { level: Number(slider.value) });
        });
        controls.appendChild(slider);
      } else if (device.type === "ac") {
        const minus = el("button", "temp-step", "−");
        minus.type = "button";
        minus.title = "Turunkan suhu";
        minus.addEventListener("click", () => setDevice(device, { temperature: (Number(device.temperature) || 24) - 1 }));
        const val = el("span", "temp-val", `${device.temperature != null ? Math.round(Number(device.temperature)) : 24}°C`);
        const plus = el("button", "temp-step", "+");
        plus.type = "button";
        plus.title = "Naikkan suhu";
        plus.addEventListener("click", () => setDevice(device, { temperature: (Number(device.temperature) || 24) + 1 }));
        controls.appendChild(minus);
        controls.appendChild(val);
        controls.appendChild(plus);
      }
      const toggle = el("button", "toggle");
      toggle.type = "button";
      toggle.setAttribute("role", "switch");
      toggle.setAttribute("aria-checked", device.on ? "true" : "false");
      toggle.title = device.on ? "Matikan" : "Nyalakan";
      toggle.setAttribute("aria-label", `Saklar ${device.name || "perangkat"}`);
      toggle.addEventListener("click", () => toggleDevice(device));
      controls.appendChild(toggle);
      item.appendChild(controls);

      const isHa = device.source === "home_assistant" || !!device.entity_id;
      if (!isHa && App.standalone !== undefined) {
        const remove = el("button", "device-remove", "✕");
        remove.type = "button";
        remove.title = "Hapus perangkat demo";
        remove.setAttribute("aria-label", `Hapus ${device.name || "perangkat"}`);
        remove.addEventListener("click", () => removeDevice(device));
        item.appendChild(remove);
      }
      box.appendChild(item);
    });
  }

  async function toggleDevice(device) {
    try {
      if (App.standalone) {
        await window.JarvisOffline.toggleDevice(device.id);
        App.devices = window.JarvisOffline.devices();
      } else {
        const res = await window.JarvisAPI.toggleDevice(device.id);
        App.devices = res.devices || App.devices;
      }
      addConsoleLine("perangkat", `${device.name || device.id} → ${device.on ? "dimatikan" : "dinyalakan"}`);
      renderDevices();
    } catch (err) {
      toast((err && err.message) || "Gagal mengubah perangkat", "error");
    }
  }

  async function setDevice(device, patch) {
    try {
      if (App.standalone) {
        const target = window.JarvisOffline.devices().find((d) => d.id === device.id) || device;
        await window.JarvisOffline.setDevice(target, patch);
        App.devices = window.JarvisOffline.devices();
      } else {
        const res = await window.JarvisAPI.setDevice(Object.assign({ id: device.id }, patch));
        App.devices = res.devices || App.devices;
      }
      const bits = [];
      if (patch.on !== undefined) bits.push(patch.on ? "nyala" : "mati");
      if (patch.level !== undefined) bits.push(`${patch.level}%`);
      if (patch.temperature !== undefined) bits.push(`${Math.round(patch.temperature)}°C`);
      addConsoleLine("perangkat", `${device.name || device.id}: ${bits.join(", ")}`);
      renderDevices();
      if (patch.level !== undefined && window.JarvisOffline) {
        // Slider lokal tidak perlu menyalakan ulang; render ulang sudah cukup.
      }
    } catch (err) {
      toast((err && err.message) || "Gagal mengatur perangkat", "error");
      renderDevices();
    }
  }

  async function addDeviceFromForm(event) {
    event.preventDefault();
    const name = $("devName").value.trim();
    const room = $("devRoom").value.trim();
    const type = $("devType").value;
    if (!name) {
      toast("Nama perangkat wajib diisi.", "error");
      return;
    }
    try {
      if (App.standalone) {
        window.JarvisOffline.addDevice(name, type, room);
        App.devices = window.JarvisOffline.devices();
      } else {
        const res = await window.JarvisAPI.addDevice({ name, type, room });
        App.devices = res.devices || App.devices;
      }
      $("devName").value = "";
      $("devRoom").value = "";
      addConsoleLine("perangkat", `Ditambahkan: ${name}`);
      toast(`Perangkat "${name}" ditambahkan.`, "good");
      renderDevices();
    } catch (err) {
      toast((err && err.message) || "Gagal menambah perangkat", "error");
    }
  }

  async function removeDevice(device) {
    try {
      if (App.standalone) {
        window.JarvisOffline.removeDevice(device.id);
        App.devices = window.JarvisOffline.devices();
      } else {
        const res = await window.JarvisAPI.removeDevice(device.id);
        App.devices = res.devices || App.devices;
      }
      addConsoleLine("perangkat", `Dihapus: ${device.name || device.id}`);
      renderDevices();
    } catch (err) {
      toast((err && err.message) || "Gagal menghapus perangkat", "error");
    }
  }

  /* ========================================================== reminders */
  async function refreshReminders() {
    if (App.standalone) {
      App.reminders = window.JarvisOffline.reminders();
    } else {
      const res = await window.JarvisAPI.reminders();
      if (res && Array.isArray(res.reminders)) App.reminders = res.reminders;
    }
    renderReminders();
  }

  function renderReminders() {
    const box = $("reminderList");
    if (!box) return;
    box.textContent = "";
    const all = (App.reminders || []).slice().sort((a, b) => String(a.due || "").localeCompare(String(b.due || "")));
    const pending = all.filter((r) => !r.fired);
    const fired = all.filter((r) => r.fired).slice(-3);
    if ($("remCount")) $("remCount").textContent = String(pending.length);
    const shown = pending.concat(fired);
    if (!shown.length) {
      box.appendChild(el("div", "list-empty", "Belum ada pengingat. Tambah lewat formulir atau chat: “ingatkan saya 10 menit lagi…”."));
      return;
    }
    shown.forEach((reminder) => {
      const item = el("div", "list-item" + (reminder.fired ? " fired" : ""));
      const main = el("div", "li-main");
      main.appendChild(document.createTextNode((reminder.fired ? "✓ " : "⏰ ") + (reminder.text || "Pengingat")));
      const bits = [];
      if (reminder.repeat === "daily") bits.push("harian");
      else if (reminder.repeat === "weekly") bits.push("mingguan");
      bits.push(fmtDue(reminder.due));
      bits.push(reminder.fired ? "sudah berbunyi" : "aktif");
      main.appendChild(el("small", "", bits.join(" · ")));
      item.appendChild(main);
      const del = el("button", "li-x", "✕");
      del.type = "button";
      del.title = "Hapus pengingat";
      del.addEventListener("click", () => deleteReminder(reminder));
      item.appendChild(del);
      box.appendChild(item);
    });
  }

  async function addReminderFromForm(event) {
    event.preventDefault();
    const time = $("remTime").value;
    if (!time) return;
    const parts = time.split(":");
    const due = new Date();
    due.setHours(Number(parts[0]) || 0, Number(parts[1]) || 0, 0, 0);
    if (due.getTime() <= Date.now()) due.setDate(due.getDate() + 1);
    const text = $("remText").value.trim() || "Pengingat";
    try {
      if (App.standalone) {
        window.JarvisOffline.addReminder(text, due.toISOString(), "none");
        App.reminders = window.JarvisOffline.reminders();
      } else {
        const res = await window.JarvisAPI.addReminder({ text, due: due.toISOString(), repeat: "none" });
        App.reminders = res.reminders || App.reminders;
      }
      $("remText").value = "";
      renderReminders();
      addConsoleLine("pengingat", `Dibuat: ${text} @ ${fmtDue(due.toISOString())}`);
      toast(`Pengingat dibuat untuk ${fmtDue(due.toISOString())}.`, "good");
    } catch (err) {
      toast((err && err.message) || "Gagal membuat pengingat", "error");
    }
  }

  async function deleteReminder(reminder) {
    try {
      if (App.standalone) {
        window.JarvisOffline.removeReminder(reminder.id);
        App.reminders = window.JarvisOffline.reminders();
      } else {
        const res = await window.JarvisAPI.removeReminder(reminder.id);
        App.reminders = res.reminders || App.reminders.filter((r) => r.id !== reminder.id);
      }
      renderReminders();
      addConsoleLine("pengingat", `Dihapus: ${reminder.text || reminder.id}`);
    } catch (err) {
      toast((err && err.message) || "Gagal menghapus pengingat", "error");
    }
  }

  function onReminderFired(reminder) {
    if (!reminder) return;
    const text = reminder.text || "Pengingat";
    toast(`⏰ Pengingat: ${text}`, "good");
    addMessage("assistant", `⏰ Pengingat: ${text}`, { source: "sistem", intent: "reminder" });
    addConsoleLine("pengingat", "Berbunyi: " + text);
    Voice.vibrate(380);
    if (shouldSpeak()) Voice.speak(`Pengingat: ${text}`, { force: true });
    refreshReminders().catch(() => {});
  }

  async function pollEvents() {
    try {
      const res = await window.JarvisAPI.events(App.eventSeq);
      const events = (res && res.events) || [];
      events.forEach((event) => {
        const seq = Number(event && event.seq) || 0;
        if (seq > App.eventSeq) App.eventSeq = seq;
        if (event && event.type === "reminder" && event.payload && event.payload.reminder) {
          onReminderFired(event.payload.reminder);
        }
      });
    } catch (_) {}
  }

  function offlineReminderTick() {
    const O = window.JarvisOffline;
    if (!O || !O.state) return;
    let fired = [];
    try { fired = O.checkReminders() || []; } catch (_) { fired = []; }
    if (fired.length) {
      fired.forEach((reminder) => onReminderFired(reminder));
    }
  }

  /* ============================================================== notes */
  async function refreshNotes() {
    if (App.standalone) {
      App.notes = window.JarvisOffline.notes();
    } else {
      const res = await window.JarvisAPI.notes();
      if (res && Array.isArray(res.notes)) App.notes = res.notes;
    }
    renderNotes();
  }

  function renderNotes() {
    const box = $("noteList");
    if (!box) return;
    box.textContent = "";
    if ($("notesCount")) $("notesCount").textContent = String((App.notes || []).length);
    const items = (App.notes || []).slice().reverse();
    if (!items.length) {
      box.appendChild(el("div", "list-empty", "Belum ada catatan."));
      return;
    }
    items.slice(0, 30).forEach((note) => {
      const item = el("div", "list-item");
      const main = el("div", "li-main");
      main.appendChild(document.createTextNode(note.text || ""));
      main.appendChild(el("small", "", fmtDue(note.at)));
      item.appendChild(main);
      const del = el("button", "li-x", "✕");
      del.type = "button";
      del.title = "Hapus catatan";
      del.addEventListener("click", () => deleteNote(note));
      item.appendChild(del);
      box.appendChild(item);
    });
  }

  async function addNoteFromForm(event) {
    event.preventDefault();
    const input = $("noteText");
    const text = input.value.trim();
    if (!text) return;
    try {
      if (App.standalone) {
        window.JarvisOffline.addNote(text);
        App.notes = window.JarvisOffline.notes();
      } else {
        const res = await window.JarvisAPI.addNote(text);
        App.notes = res.notes || App.notes;
      }
      input.value = "";
      renderNotes();
      addConsoleLine("catatan", text.slice(0, 120));
      toast("Catatan disimpan.", "good");
    } catch (err) {
      toast((err && err.message) || "Gagal menyimpan catatan", "error");
    }
  }

  async function deleteNote(note) {
    try {
      if (App.standalone) {
        window.JarvisOffline.removeNote(note.id);
        App.notes = window.JarvisOffline.notes();
      } else {
        const res = await window.JarvisAPI.removeNote(note.id);
        App.notes = res.notes || App.notes.filter((n) => n.id !== note.id);
      }
      renderNotes();
      addConsoleLine("catatan", "Catatan dihapus");
    } catch (err) {
      toast((err && err.message) || "Gagal menghapus catatan", "error");
    }
  }

  /* ============================================================== facts */
  async function refreshFacts() {
    if (App.standalone) {
      App.facts = window.JarvisOffline.facts();
    } else {
      const res = await window.JarvisAPI.facts();
      if (res && Array.isArray(res.facts)) App.facts = res.facts;
    }
    renderFacts();
  }

  function renderFacts() {
    const box = $("factList");
    if (!box) return;
    box.textContent = "";
    const facts = App.facts || [];
    if (!facts.length) {
      box.appendChild(el("div", "list-empty", "Belum ada memori khusus."));
      return;
    }
    facts.forEach((fact, index) => {
      const chip = el("span", "fact-chip");
      const text = el("span", "", fact);
      text.title = fact;
      chip.appendChild(text);
      const del = el("button", "", "✕");
      del.type = "button";
      del.title = "Hapus memori";
      del.addEventListener("click", () => deleteFact(index));
      chip.appendChild(del);
      box.appendChild(chip);
    });
  }

  async function addFactFromForm(event) {
    event.preventDefault();
    const input = $("factText");
    const text = input.value.trim();
    if (!text) return;
    try {
      if (App.standalone) {
        App.facts = window.JarvisOffline.addFact(text);
      } else {
        const res = await window.JarvisAPI.addFact(text);
        App.facts = res.facts || App.facts;
      }
      input.value = "";
      renderFacts();
    } catch (err) {
      toast((err && err.message) || "Gagal menyimpan memori", "error");
    }
  }

  async function deleteFact(index) {
    try {
      if (App.standalone) {
        App.facts = window.JarvisOffline.removeFact(index);
      } else {
        const res = await window.JarvisAPI.removeFact(index);
        App.facts = res.facts || App.facts;
      }
      renderFacts();
    } catch (err) {
      toast((err && err.message) || "Gagal menghapus memori", "error");
    }
  }

  /* ============================================================ console */
  function consoleLineNode(entry) {
    const row = el("div");
    row.appendChild(el("span", "t", entry.t || "--:--:--"));
    row.appendChild(el("b", "", entry.kind || "log"));
    row.appendChild(document.createTextNode(entry.text || ""));
    return row;
  }
  function renderConsole(entries) {
    const box = $("consoleLines");
    if (!box) return;
    box.textContent = "";
    App.consoleEntries = (entries || []).slice(-60);
    const frag = document.createDocumentFragment();
    App.consoleEntries.forEach((entry) => frag.appendChild(consoleLineNode(entry)));
    box.appendChild(frag);
    box.scrollTop = box.scrollHeight;
  }
  function addConsoleLine(kind, text) {
    const entry = { t: localTimeStamp(new Date()), kind: kind || "log", text: String(text || "").slice(0, 220) };
    App.consoleEntries.push(entry);
    if (App.consoleEntries.length > 80) App.consoleEntries = App.consoleEntries.slice(-80);
    const box = $("consoleLines");
    if (!box) return;
    box.appendChild(consoleLineNode(entry));
    while (box.children.length > 80) box.removeChild(box.firstChild);
    box.scrollTop = box.scrollHeight;
  }

  /* ============================================================ messages */
  function sourceLabel(source) {
    const s = String(source || "offline").toLowerCase();
    if (s === "ollama") return "OLLAMA";
    if (s === "openai" || s === "api") return "API AI";
    if (s === "sistem" || s === "system") return "SISTEM";
    if (s === "user") return "ANDA";
    return "LOKAL";
  }

  function addMessage(role, text, opts) {
    const options = opts || {};
    const box = $("messages");
    if (!box) return null;
    const kind = role === "user" ? "user" : "assistant";
    const wrap = el("div", "msg " + kind + (options.error ? " error" : ""));
    wrap.appendChild(el("div", "bubble", text == null ? "" : String(text)));
    if (kind === "assistant") {
      const meta = el("div", "meta");
      const srcKey = String(options.source || "offline").toLowerCase();
      const src = el("span", "src" + (srcKey === "ollama" || srcKey === "openai" || srcKey === "api" ? " ai" : ""), sourceLabel(options.source));
      meta.appendChild(src);
      if (options.intent) meta.appendChild(el("span", "", String(options.intent).replace(/_/g, " ")));
      meta.appendChild(el("span", "", localTimeStamp(new Date())));
      wrap.appendChild(meta);
      const actions = el("div", "msg-actions");
      const speakBtn = el("button", "speak-btn", "🔊 Bicara");
      speakBtn.type = "button";
      speakBtn.title = "Bacakan pesan ini";
      speakBtn.addEventListener("click", () => {
        if (!Voice.speak(String(text || ""), { force: true })) toast("Suara tidak tersedia di perangkat ini.", "error");
      });
      actions.appendChild(speakBtn);
      wrap.appendChild(actions);
    }
    box.appendChild(wrap);
    box.scrollTop = box.scrollHeight;
    return wrap;
  }

  function welcomeText() {
    const cfg = App.cfg || {};
    const d = new Date();
    const mode = App.standalone ? "Mode mandiri aktif" : "Sistem lokal aktif";
    return `${greetingForHour(d)}, ${cfg.user_name || "Tuan"}. Saya ${cfg.assistant_name || "JARVIS"}. ${mode} — klik mikrofon atau ketik perintah.`;
  }

  function renderMessages(history) {
    const box = $("messages");
    if (!box) return;
    box.textContent = "";
    const items = Array.isArray(history) ? history : [];
    let count = 0;
    items.forEach((entry) => {
      if (!entry || !entry.text) return;
      if (entry.role !== "user" && entry.role !== "assistant") return;
      addMessage(entry.role, entry.text, { source: entry.source, intent: entry.intent });
      count++;
    });
    if (!count) addMessage("assistant", welcomeText(), { source: "sistem", intent: "sapa" });
  }

  async function clearHistory(showToast) {
    try {
      if (App.standalone) {
        window.JarvisOffline.clearHistory();
      } else {
        await window.JarvisAPI.clearHistory();
      }
      App.history = [];
      renderMessages([]);
      addConsoleLine("chat", "Riwayat percakapan dibersihkan");
      if (showToast !== false) toast("Riwayat percakapan dibersihkan.", "good");
    } catch (err) {
      toast((err && err.message) || "Gagal membersihkan riwayat", "error");
    }
  }

  /* ================================================================ chat */
  function shouldSpeak() {
    const toggle = $("ttsToggle");
    return !!(toggle && toggle.checked) && App.cfg?.voice?.enabled !== false;
  }

  function handleVoiceState(state) {
    const info = state || {};
    if ($("voiceState")) $("voiceState").textContent = info.text || "Suara siap";
    const active = !!(info.listening || Voice.listening || Voice.wakeMode);
    if ($("btnMic")) $("btnMic").classList.toggle("active", active);
    if ($("btnMicChat")) $("btnMicChat").classList.toggle("active", active);
    if ($("wakeToggle")) $("wakeToggle").checked = !!(Voice.wakeMode && active);
    refreshOrbState();
    maybeResumeWake();
  }

  function refreshOrbState() {
    let state = "idle";
    if (App.thinking) state = "thinking";
    else if (Voice.speaking) state = "speaking";
    else if (Voice.listening || Voice.wakeMode) state = "listening";
    const stage = $("orbStage");
    if (stage) {
      stage.classList.remove("listening", "thinking", "speaking");
      if (state !== "idle") stage.classList.add(state);
    }
    const labels = {
      idle: ["SIAP", "Klik mikrofon untuk bicara"],
      listening: ["MENDENGAR", Voice.wakeMode ? `Mode bangun — ucapkan "${App.cfg?.wake_word || "jarvis"}, …"` : "Saya mendengarkan…"],
      thinking: ["BERPIKIR", "Memproses permintaan…"],
      speaking: ["BERBICARA", "Menyampaikan jawaban…"],
    };
    const pair = labels[state];
    if ($("orbState")) $("orbState").textContent = pair[0];
    if ($("orbSub") && App.orbState !== state) $("orbSub").textContent = pair[1];
    if ($("orbSub") && state === "idle") $("orbSub").textContent = pair[1];
    App.orbState = state;
    Hud.setState(state);
  }

  function setThinking(on) {
    App.thinking = !!on;
    const typing = $("typing");
    if (typing) typing.classList.toggle("is-hidden", !App.thinking);
    refreshOrbState();
  }

  function toggleMic() {
    if (Voice.listening || Voice.wakeMode) {
      App._resumeWakeAfterSpeak = false;
      Voice.stopListening();
    } else {
      App._resumeWakeAfterSpeak = false;
      const ok = Voice.startListening();
      if (!ok) {
        // Pesan kesalahan sudah ditampilkan oleh modul suara.
      }
    }
  }

  function handleVoiceResult(text, meta) {
    const value = String(text || "").trim();
    if (!value) return;
    const wasWake = !!(meta && meta.wake);
    if (value === "__wake__") {
      addConsoleLine("suara", "Kata bangun terdeteksi");
      App._resumeWakeAfterSpeak = true;
      Voice.stopListening();
      if ($("wakeToggle")) $("wakeToggle").checked = false;
      const name = App.cfg?.user_name || "Tuan";
      Voice.speak(`Ya, saya di sini, ${name}.`, { force: true });
      setTimeout(maybeResumeWake, 5000);
      return;
    }
    App._resumeWakeAfterSpeak = wasWake;
    if (wasWake) {
      Voice.stopListening();
      if ($("wakeToggle")) $("wakeToggle").checked = false;
    }
    addConsoleLine("suara", "Dikenali: " + value.slice(0, 90));
    sendChat(value, { voice: true });
  }

  function maybeResumeWake() {
    if (!App._resumeWakeAfterSpeak) return;
    if (App.chatBusy || App.thinking || Voice.speaking || Voice.listening) return;
    App._resumeWakeAfterSpeak = false;
    const ok = Voice.setWakeMode(true);
    if ($("wakeToggle")) $("wakeToggle").checked = !!ok;
  }

  async function sendChat(rawText, opts) {
    const text = String(rawText || "").trim();
    if (!text || App.chatBusy) return;
    App.chatBusy = true;
    const input = $("input");
    if (input) {
      input.value = "";
      autoGrow(input);
    }
    addMessage("user", text);
    setThinking(true);
    let result = null;
    try {
      if (App.standalone) {
        result = await window.JarvisOfflineBrain.chat(text, { system: App.system || {} });
      } else {
        result = await window.JarvisAPI.chat(text);
      }
      await handleChatResult(result || {}, text);
    } catch (err) {
      const message = (err && err.message) || "Gagal menghubungi JARVIS.";
      addMessage("assistant", `Maaf, terjadi kendala: ${message}`, { source: "sistem", intent: "galat", error: true });
      addConsoleLine("galat", message);
      toast(message, "error");
    } finally {
      App.chatBusy = false;
      setThinking(false);
      setTimeout(maybeResumeWake, 450);
    }
  }

  async function handleChatResult(result, userText) {
    const reply = result.reply || "(Tidak ada jawaban.)";
    const source = result.source || "offline";
    addMessage("assistant", reply, { source, intent: result.intent });
    addConsoleLine("chat", `"${String(userText).slice(0, 60)}" → ${result.intent || "jawaban"} (${source})`);

    const actions = Array.isArray(result.actions) ? result.actions : [];
    for (const action of actions) {
      if (!action || !action.type) continue;
      try {
        if (action.type === "system") await refreshSystemFromServer();
        else if (action.type === "weather") {
          if (result.data && result.data.ok) { App.weather = result.data; renderWeather(); }
          else await refreshWeather(false);
        } else if (action.type === "devices") await refreshDevices(false);
        else if (action.type === "reminders") await refreshReminders();
        else if (action.type === "notes") await refreshNotes();
        else if (action.type === "config") await reloadConfig();
        else if (action.type === "camera") await runVisionAction(action.action || "analyze");
        else if (action.type === "toast" && action.text) toast(action.text, "good");
      } catch (_) { /* aksi tambahan tidak boleh menggagalkan balasan */ }
    }

    // Sinkronisasi ringan data yang mungkin berubah lewat perintah chat.
    if (result.intent && /^home_|^reminder_|^note_|^memory_|^vision_start/.test(result.intent)) {
      try {
        if (/^home_/.test(result.intent)) await refreshDevices(false);
        if (/^reminder_/.test(result.intent)) await refreshReminders();
        if (/^note_/.test(result.intent)) await refreshNotes();
        if (/^memory_/.test(result.intent)) await refreshFacts();
      } catch (_) {}
    }

    if (shouldSpeak()) {
      const ok = Voice.speak(reply, { force: false });
      if (!ok && Voice.native === false && Voice.speechSupported === false && !App._ttsWarned) {
        App._ttsWarned = true;
      }
    }
  }

  async function refreshSystemFromServer() {
    if (App.standalone) {
      await refreshOfflineBattery();
      App.system = buildOfflineSystem();
      renderSystem();
      return;
    }
    const res = await window.JarvisAPI.system();
    if (res && res.system) {
      App.system = res.system;
      renderSystem();
    }
  }

  async function runVisionAction(action) {
    if (action === "stop") {
      Vision.stop();
      return;
    }
    if (window.innerWidth <= 1180) setTab("vision");
    if (action === "start") {
      await Vision.start();
      return;
    }
    if (action === "snapshot") {
      if (!Vision.isRunning()) await Vision.start();
      Vision.snapshot();
      return;
    }
    if (action === "analyze") {
      const describe = !!(App.cfg && App.cfg.vision && App.cfg.vision.ai_describe) || App.__forceDescribe === true;
      const result = await Vision.analyze({ describe });
      if (result && result.ok === false && result.error && action === "analyze") {
        // Pesan galat sudah ditampilkan di panel vision.
      }
    }
  }

  /* ================================================================ tabs */
  function setDockActive(tab) {
    document.querySelectorAll("[data-tab-go]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tabGo === tab);
    });
  }
  function setTab(tab) {
    if (tab === "settings") {
      openSettings();
      return;
    }
    const allowed = ["hud", "vision", "chat", "home"];
    const target = allowed.includes(tab) ? tab : "hud";
    document.body.dataset.tab = target;
    setDockActive(target);
  }
  function openSettings() {
    if (!App.cfg) return;
    const modal = $("settingsModal");
    if (!modal) return;
    populateSettings();
    modal.classList.remove("is-hidden");
    setDockActive("settings");
    switchSettingsTab("ai");
    setSettingsResult("", "");
    updateDataInfo();
  }
  function closeSettings() {
    const modal = $("settingsModal");
    if (modal) modal.classList.add("is-hidden");
    setDockActive(document.body.dataset.tab || "hud");
  }
  function switchSettingsTab(name) {
    document.querySelectorAll("[data-settings-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.settingsTab === name);
    });
    document.querySelectorAll("[data-settings-pane]").forEach((pane) => {
      pane.classList.toggle("active", pane.dataset.settingsPane === name);
    });
  }

  /* ============================================================ settings */
  function setInput(id, value) {
    const node = $(id);
    if (!node) return;
    if (node.type === "checkbox") node.checked = !!value;
    else node.value = value == null ? "" : String(value);
  }
  function setText(id, text) {
    const node = $(id);
    if (node) node.textContent = text == null ? "" : String(text);
  }
  function setSettingsResult(text, kind) {
    const node = $("settingsResult");
    if (!node) return;
    node.textContent = text || "";
    node.classList.remove("good", "bad");
    if (kind) node.classList.add(kind);
  }

  function populateSettings() {
    const cfg = App.cfg;
    if (!cfg) return;
    const ai = cfg.ai || {};
    const voice = cfg.voice || {};
    const vision = cfg.vision || {};
    const weather = cfg.weather || {};
    const home = cfg.home || {};
    const ui = cfg.ui || {};

    setInput("cfgAiMode", ai.mode || "auto");
    setInput("cfgOllamaUrl", ai.ollama_url || "");
    setInput("cfgOllamaModel", ai.ollama_model || "");
    setInput("cfgVisionModel", ai.ollama_vision_model || "");
    setInput("cfgTemperature", ai.temperature != null ? ai.temperature : 0.7);
    setInput("cfgOpenaiBase", ai.openai_base || "");
    setInput("cfgOpenaiModel", ai.openai_model || "");
    setInput("cfgOpenaiKey", "");
    const openaiFlag = $("openaiKeySet");
    if (openaiFlag) openaiFlag.classList.toggle("is-hidden", !ai.openai_key_set);

    setInput("cfgVoiceEnabled", voice.enabled !== false);
    setInput("cfgAutoSpeak", voice.auto_speak !== false);
    setInput("cfgRate", voice.rate != null ? voice.rate : 1);
    setInput("cfgPitch", voice.pitch != null ? voice.pitch : 0.9);
    setInput("cfgVoiceLang", voice.lang || "id-ID");
    setInput("cfgWakeWord", cfg.wake_word || "jarvis");
    setText("rateVal", Number(voice.rate != null ? voice.rate : 1).toFixed(1));
    setText("pitchVal", Number(voice.pitch != null ? voice.pitch : 0.9).toFixed(1));

    setInput("cfgVisionEnabled", vision.enabled !== false);
    setInput("cfgAiDescribe", !!vision.ai_describe);
    setInput("cfgSensitivity", vision.motion_sensitivity != null ? vision.motion_sensitivity : 28);
    setInput("cfgInterval", vision.analyze_interval_ms != null ? vision.analyze_interval_ms : 1500);
    setText("sensVal", String(vision.motion_sensitivity != null ? vision.motion_sensitivity : 28));

    setInput("cfgCity", weather.city || "Jakarta");
    setInput("cfgLat", weather.lat != null ? weather.lat : -6.2088);
    setInput("cfgLon", weather.lon != null ? weather.lon : 106.8456);
    setInput("cfgCacheMinutes", weather.cache_minutes != null ? weather.cache_minutes : 10);
    const cityResults = $("cityResults");
    if (cityResults) cityResults.textContent = "";

    setInput("cfgHaUrl", home.ha_url || "");
    setInput("cfgHaToken", "");
    setInput("cfgDemo", home.demo !== false);
    setInput("cfgSyncInterval", home.sync_interval != null ? home.sync_interval : 30);
    const haFlag = $("haTokenSet");
    if (haFlag) haFlag.classList.toggle("is-hidden", !home.ha_token_set);
    setText("haResult", "—");

    setInput("cfgAssistantName", cfg.assistant_name || "JARVIS");
    setInput("cfgUserName", cfg.user_name || "Tuan");
    setInput("cfgTimezone", cfg.timezone || "Asia/Jakarta");
    setInput("cfgLanguage", cfg.language || "id");
    setInput("cfgReducedMotion", !!ui.reduced_motion);
    setInput("cfgShowConsole", ui.show_console !== false);

    setText("aiTestResult", "—");
    setText("voiceTestResult", "—");
    if (cityResults) cityResults.textContent = "";
  }

  function collectSettings() {
    const num = (id, fallback) => {
      const v = parseFloat(($(id) || {}).value);
      return Number.isFinite(v) ? v : fallback;
    };
    const val = (id) => (($(id) || {}).value || "").trim();
    const chk = (id) => !!(($(id) || {}).checked);

    const ai = {
      mode: val("cfgAiMode") || "auto",
      ollama_url: val("cfgOllamaUrl") || "http://127.0.0.1:11434",
      ollama_model: val("cfgOllamaModel"),
      ollama_vision_model: val("cfgVisionModel"),
      openai_base: val("cfgOpenaiBase") || "https://api.openai.com/v1",
      openai_model: val("cfgOpenaiModel") || "gpt-4o-mini",
      temperature: num("cfgTemperature", 0.7),
    };
    const key = ($("cfgOpenaiKey") || {}).value || "";
    if (key.trim()) ai.openai_key = key.trim();

    const voice = {
      enabled: chk("cfgVoiceEnabled"),
      auto_speak: chk("cfgAutoSpeak"),
      rate: num("cfgRate", 1),
      pitch: num("cfgPitch", 0.9),
      lang: val("cfgVoiceLang") || "id-ID",
    };
    const vision = {
      enabled: chk("cfgVisionEnabled"),
      ai_describe: chk("cfgAiDescribe"),
      motion_sensitivity: Math.round(num("cfgSensitivity", 28)),
      analyze_interval_ms: Math.round(num("cfgInterval", 1500)),
    };
    const weather = {
      city: val("cfgCity") || "Jakarta",
      lat: num("cfgLat", -6.2088),
      lon: num("cfgLon", 106.8456),
      cache_minutes: Math.round(num("cfgCacheMinutes", 10)),
    };
    const home = {
      ha_url: val("cfgHaUrl"),
      demo: chk("cfgDemo"),
      sync_interval: Math.round(num("cfgSyncInterval", 30)),
    };
    const token = ($("cfgHaToken") || {}).value || "";
    if (token.trim()) home.ha_token = token.trim();

    return {
      assistant_name: val("cfgAssistantName") || "JARVIS",
      user_name: val("cfgUserName") || "Tuan",
      timezone: val("cfgTimezone") || "Asia/Jakarta",
      language: val("cfgLanguage") === "en" ? "en" : "id",
      wake_word: (val("cfgWakeWord") || "jarvis").toLowerCase(),
      ai,
      voice,
      vision,
      weather,
      home,
      ui: {
        reduced_motion: chk("cfgReducedMotion"),
        show_console: chk("cfgShowConsole"),
      },
    };
  }

  async function onSettingsSubmit(event) {
    event.preventDefault();
    const patch = collectSettings();
    setSettingsResult("Menyimpan…", "");
    try {
      let cfg;
      if (App.standalone) {
        cfg = window.JarvisOffline.updateConfig(patch);
      } else {
        const res = await window.JarvisAPI.updateConfig(patch);
        cfg = res.config;
      }
      lsRemove("jarvis.ui.speak");
      applyConfig(cfg);
      populateSettings();
      setSettingsResult("Pengaturan disimpan.", "good");
      toast("Pengaturan disimpan.", "good");
      addConsoleLine("konfigurasi", "Pengaturan diperbarui");
      updateDataInfo();

      const aiTouched = !!(patch.ai || patch.voice || patch.wake_word);
      const homeTouched = !!(patch.home && ("ha_url" in patch.home || "ha_token" in patch.home || "sync_interval" in patch.home || "demo" in patch.home));
      const weatherTouched = !!(patch.weather && ("city" in patch.weather || "lat" in patch.weather || "lon" in patch.weather || "cache_minutes" in patch.weather));
      if (aiTouched) refreshAIStatus(true).catch(() => {});
      if (weatherTouched) refreshWeather(true).catch(() => {});
      if (homeTouched) refreshDevices(true).catch(() => {});
    } catch (err) {
      const message = (err && err.message) || "Gagal menyimpan pengaturan.";
      setSettingsResult(message, "bad");
      toast(message, "error");
    }
  }

  async function onAiTest() {
    setText("aiTestResult", "Menguji…");
    const node = $("aiTestResult");
    if (node) { node.classList.remove("good", "bad"); }
    try {
      if (App.standalone) {
        const status = await window.JarvisOfflineBrain.getAIStatus(true);
        if (status.active === "offline") {
          setText("aiTestResult", "Belum ada model AI aktif. Periksa URL Ollama atau API online, lalu Simpan Pengaturan.");
          if (node) node.classList.add("bad");
          return;
        }
        const result = await window.JarvisOfflineBrain.callAI("Balas dengan satu kata: siap");
        if (result && result.reply) {
          setText("aiTestResult", `Terhubung ke ${result.source} (${result.model || "model"}): "${result.reply.slice(0, 80)}"`);
          if (node) node.classList.add("good");
        } else {
          setText("aiTestResult", (result && result.error) || "Koneksi AI gagal.");
          if (node) node.classList.add("bad");
        }
      } else {
        const res = await window.JarvisAPI.aiTest();
        const result = (res && res.result) || {};
        const ok = !!(res && res.ok);
        setText("aiTestResult", result.message || (ok ? "Koneksi AI berhasil." : "Koneksi AI gagal."));
        if (node) node.classList.add(ok ? "good" : "bad");
        refreshAIStatus(true).catch(() => {});
      }
    } catch (err) {
      setText("aiTestResult", (err && err.message) || "Koneksi AI gagal.");
      if (node) node.classList.add("bad");
    }
  }

  function onVoiceTest() {
    const ok = Voice.speak("Halo, saya JARVIS. Suara saya siap membantu Anda.", { force: true });
    setText("voiceTestResult", ok ? "Sedang membacakan contoh suara…" : "TTS tidak didukung di browser/perangkat ini.");
    const node = $("voiceTestResult");
    if (node) {
      node.classList.remove("good", "bad");
      node.classList.add(ok ? "good" : "bad");
    }
  }

  async function onSearchCity() {
    const q = ($("cfgCity") || {}).value ? $("cfgCity").value.trim() : "";
    const box = $("cityResults");
    if (!box) return;
    box.textContent = "";
    if (!q) {
      toast("Tulis nama kota terlebih dahulu.", "error");
      return;
    }
    box.appendChild(el("span", "result-text", "Mencari…"));
    try {
      let results;
      if (App.standalone) {
        results = await window.JarvisOffline.searchCity(q);
      } else {
        const res = await window.JarvisAPI.searchCity(q);
        results = res.results || [];
      }
      box.textContent = "";
      if (!results.length) {
        box.appendChild(el("span", "result-text bad", "Kota tidak ditemukan atau koneksi gagal."));
        return;
      }
      results.forEach((r) => {
        const btn = el("button", "", `${r.name}${r.admin1 ? ", " + r.admin1 : ""}${r.country ? " · " + r.country : ""}`);
        btn.type = "button";
        btn.addEventListener("click", () => {
          setInput("cfgLat", Number(r.lat).toFixed(4));
          setInput("cfgLon", Number(r.lon).toFixed(4));
          setInput("cfgCity", r.name);
          toast(`Koordinat ${r.name} diisi. Tekan Simpan Pengaturan.`, "good");
        });
        box.appendChild(btn);
      });
    } catch (err) {
      box.textContent = "";
      box.appendChild(el("span", "result-text bad", (err && err.message) || "Pencarian gagal."));
    }
  }

  async function onHaSync() {
    setText("haResult", "Menyinkronkan…");
    const node = $("haResult");
    if (node) node.classList.remove("good", "bad");
    try {
      let res;
      if (App.standalone) {
        res = await window.JarvisOffline.syncHA(true);
        App.devices = window.JarvisOffline.devices();
        App.homeSource = window.JarvisOffline.haConfigured() && window.JarvisOffline.haCache.devices.length ? "home_assistant" : "demo";
        App.homeError = window.JarvisOffline.haCache.error;
        renderDevices();
      } else {
        res = await window.JarvisAPI.syncHA();
        App.devices = res.devices || App.devices;
        App.homeSource = res.source || App.homeSource;
        App.homeError = res.error || null;
        renderDevices();
      }
      if (res && res.ok) {
        setText("haResult", `Sinkron: ${res.count != null ? res.count : (res.devices || App.devices).length} perangkat (${res.source || App.homeSource}).`);
        if (node) node.classList.add("good");
      } else {
        setText("haResult", "Gagal: " + ((res && res.error) || "Home Assistant tidak menjawab."));
        if (node) node.classList.add("bad");
      }
      updateDataInfo();
    } catch (err) {
      setText("haResult", (err && err.message) || "Sinkronisasi gagal.");
      if (node) node.classList.add("bad");
    }
  }

  function downloadJson(filename, data) {
    const text = JSON.stringify(data, null, 2);
    if (App.standalone && App.native && typeof window.JarvisNative.simpanBerkas === "function") {
      try {
        const path = window.JarvisNative.simpanBerkas(filename, text);
        if (path) {
          toast("Cadangan disimpan: " + path, "good");
          return;
        }
      } catch (_) {}
    }
    try {
      const blob = new Blob([text], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      toast("Berkas cadangan diunduh.", "good");
    } catch (err) {
      toast("Gagal mengunduh cadangan: " + ((err && err.message) || err), "error");
    }
  }

  async function onExport() {
    try {
      let data;
      if (App.standalone) {
        data = window.JarvisOffline.exportData();
      } else {
        data = await window.JarvisAPI.exportData();
      }
      const now = new Date();
      const stamp = `${now.getFullYear()}${pad2(now.getMonth() + 1)}${pad2(now.getDate())}-${pad2(now.getHours())}${pad2(now.getMinutes())}`;
      downloadJson(`jarvis-backup-${stamp}.json`, data);
    } catch (err) {
      toast((err && err.message) || "Gagal mengekspor data.", "error");
    }
  }

  function onImportFile(event) {
    const input = event.target;
    const file = input.files && input.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const payload = JSON.parse(String(reader.result || ""));
        if (!payload || typeof payload !== "object") throw new Error("Berkas cadangan tidak valid.");
        if (App.standalone) {
          window.JarvisOffline.importData(payload);
        } else {
          await window.JarvisAPI.importData(payload);
        }
        // Muat ulang seluruh data sesuai mode.
        if ($("app")) {
          if (App.standalone) {
            // Offline.init membaca ulang localStorage; config sudah diperbarui oleh importData.
            window.JarvisOffline.init();
            applyConfig(window.JarvisOffline.publicConfig());
            App.history = window.JarvisOffline.history(80);
            App.notes = window.JarvisOffline.notes();
            App.facts = window.JarvisOffline.facts();
            App.reminders = window.JarvisOffline.reminders();
            App.devices = window.JarvisOffline.devices();
          } else {
            const s = await window.JarvisAPI.state();
            applyConfig(s.config);
            App.history = s.history || [];
            App.notes = s.notes || [];
            App.facts = s.facts || [];
            App.reminders = s.reminders || [];
            App.devices = s.devices || [];
            App.weather = s.weather || App.weather;
          }
          renderMessages(App.history);
          renderNotes();
          renderFacts();
          renderReminders();
          renderDevices();
          if (App.weather) renderWeather();
          populateSettings();
          updateDataInfo();
          setSettingsResult("Cadangan berhasil diimpor.", "good");
          toast("Cadangan berhasil diimpor.", "good");
          addConsoleLine("backup", "Data dipulihkan dari cadangan");
          refreshAIStatus(true).catch(() => {});
        }
      } catch (err) {
        const message = (err && err.message) || "Berkas cadangan tidak valid.";
        setSettingsResult(message, "bad");
        toast(message, "error");
      } finally {
        input.value = "";
      }
    };
    reader.onerror = () => {
      setSettingsResult("Gagal membaca berkas.", "bad");
      input.value = "";
    };
    reader.readAsText(file);
  }

  async function onResetConfig() {
    if (!window.confirm("Kembalikan semua pengaturan JARVIS ke bawaan? Data catatan, memori, dan pengingat tidak dihapus.")) return;
    try {
      let cfg;
      if (App.standalone) cfg = window.JarvisOffline.resetConfig();
      else { const res = await window.JarvisAPI.resetConfig(); cfg = res.config; }
      lsRemove("jarvis.ui.speak");
      applyConfig(cfg);
      populateSettings();
      updateDataInfo();
      setSettingsResult("Pengaturan dikembalikan ke bawaan.", "good");
      toast("Pengaturan direset.", "good");
      addConsoleLine("konfigurasi", "Pengaturan dikembalikan ke bawaan");
      refreshAIStatus(true).catch(() => {});
      refreshWeather(false).catch(() => {});
      refreshDevices(false).catch(() => {});
    } catch (err) {
      setSettingsResult((err && err.message) || "Gagal mereset pengaturan.", "bad");
      toast((err && err.message) || "Gagal mereset pengaturan.", "error");
    }
  }

  async function onClearHistoryClick() {
    if (!window.confirm("Hapus seluruh riwayat percakapan?")) return;
    await clearHistory(false);
    setSettingsResult("Riwayat percakapan dihapus.", "good");
    toast("Riwayat percakapan dihapus.", "good");
    updateDataInfo();
  }

  function updateDataInfo() {
    const node = $("dataInfo");
    if (!node) return;
    const version = (App.state && App.state.version) || "1.0.0";
    const lines = [
      `Mode        : ${App.standalone ? (App.native ? "APK mandiri (localStorage + jembatan native)" : "Mandiri (localStorage)") : "Server lokal Python (/api)"}`,
      `Versi       : ${version}`,
      `Perangkat   : ${(App.devices || []).length}`,
      `Pengingat   : ${(App.reminders || []).filter((r) => !r.fired).length} aktif`,
      `Catatan     : ${(App.notes || []).length}`,
      `Memori      : ${(App.facts || []).length}`,
      `AI          : ${(App.ai && App.ai.active) || "offline"}`,
    ];
    if (App.standalone && App.native) lines.push("APK         : aset www lokal, TTS & pengenal suara Android");
    node.textContent = lines.join("\n");
  }

  /* ============================================================== toast */
  let toastTimer = null;
  function toast(text, kind) {
    const node = $("toast");
    if (!node) return;
    node.textContent = String(text || "");
    node.className = "toast show" + (kind ? " " + kind : "");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      node.className = "toast" + (kind ? " " + kind : "");
    }, 3600);
  }

  /* ============================================================== events */
  function autoGrow(textarea) {
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = Math.min(120, Math.max(38, textarea.scrollHeight)) + "px";
  }

  function bindStatic() {
    const on = (id, evt, fn) => {
      const node = $(id);
      if (node) node.addEventListener(evt, fn);
    };

    // Navigasi
    on("brandBtn", "click", () => setTab("hud"));
    on("btnSettings", "click", openSettings);
    document.querySelectorAll("[data-tab-go]").forEach((btn) => {
      btn.addEventListener("click", () => setTab(btn.dataset.tabGo));
    });
    document.querySelectorAll("[data-close-settings]").forEach((btn) => {
      btn.addEventListener("click", closeSettings);
    });
    document.querySelectorAll("[data-settings-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchSettingsTab(btn.dataset.settingsTab));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        const modal = $("settingsModal");
        if (modal && !modal.classList.contains("is-hidden")) closeSettings();
      }
    });

    // Chat
    on("composer", "submit", (event) => {
      event.preventDefault();
      sendChat($("input") ? $("input").value : "");
    });
    const input = $("input");
    if (input) {
      input.addEventListener("input", () => autoGrow(input));
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          sendChat(input.value);
        }
      });
    }
    on("btnNewChat", "click", () => clearHistory(true));
    document.querySelectorAll("#quickChips [data-say], #chatChips [data-say]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const say = btn.dataset.say || "";
        if (say) sendChat(say);
      });
    });

    // Suara
    on("btnMic", "click", toggleMic);
    on("btnMicChat", "click", toggleMic);
    on("ttsToggle", "change", () => {
      const checked = $("ttsToggle").checked;
      lsSet("jarvis.ui.speak", checked ? "1" : "0");
      if (!checked) Voice.stopSpeaking();
    });
    on("wakeToggle", "change", () => {
      const want = $("wakeToggle").checked;
      if (want) {
        App._resumeWakeAfterSpeak = false;
        if (Voice.speaking) Voice.stopSpeaking();
        const ok = Voice.setWakeMode(true);
        if (!ok) $("wakeToggle").checked = false;
        else toast(`Mode bangun aktif. Ucapkan "${App.cfg?.wake_word || "jarvis"}, …"`, "good");
      } else {
        App._resumeWakeAfterSpeak = false;
        Voice.stopListening();
        $("wakeToggle").checked = false;
      }
    });

    // Tombol kamera (mulai/berhenti/snapshot/analisis) diikat oleh vision.js.

    // Form panel kiri
    on("deviceForm", "submit", addDeviceFromForm);
    on("reminderForm", "submit", addReminderFromForm);
    on("noteForm", "submit", addNoteFromForm);
    on("factForm", "submit", addFactFromForm);

    // Pengaturan
    on("settingsForm", "submit", onSettingsSubmit);
    on("btnAiTest", "click", onAiTest);
    on("btnVoiceTest", "click", onVoiceTest);
    on("btnSearchCity", "click", onSearchCity);
    on("btnHaSync", "click", onHaSync);
    on("btnExport", "click", onExport);
    on("btnImport", "click", () => { const f = $("importFile"); if (f) f.click(); });
    on("importFile", "change", onImportFile);
    on("btnReset", "click", onResetConfig);
    on("btnClearHistory", "click", onClearHistoryClick);

    const ranges = [["cfgRate", "rateVal"], ["cfgPitch", "pitchVal"], ["cfgSensitivity", "sensVal"]];
    ranges.forEach(([inputId, labelId]) => {
      const node = $(inputId);
      if (node) node.addEventListener("input", () => {
        const v = Number(node.value);
        setText(labelId, inputId === "cfgSensitivity" ? String(Math.round(v)) : v.toFixed(1));
      });
    });

    window.addEventListener("online", () => { App.online = true; updateNetBadge(); });
    window.addEventListener("offline", () => { App.online = false; updateNetBadge(); });
    App.online = navigator.onLine !== false;

    window.addEventListener("beforeunload", () => {
      App.timers.forEach((id) => clearInterval(id));
      try { Vision.stop(); } catch (_) {}
    });
  }

  // Titik masuk.
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => App.boot());
  } else {
    App.boot();
  }

  window.JarvisApp = App;
})();
