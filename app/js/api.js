/* JARVIS AI — lapisan jaringan & API.
 * Berjalan di dua mode:
 *  - server  : UI dilayani oleh server.py (Python) dan memakai /api/*
 *  - mandiri : dibuka dari APK (file://) atau saat server tidak ada; memakai
 *              Offline store + panggilan HTTP langsung lewat jembatan native.
 */
(function () {
  "use strict";

  const Native = window.JarvisNative || null;
  const hasNativeHttp = !!(Native && typeof Native.httpFetch === "function");
  const pending = new Map();
  let seq = 0;
  let standalone = window.location.protocol === "file:" || !!window.JARVIS_STANDALONE;

  window.JarvisNativeBridge = {
    onHttp(id, status, body) {
      const entry = pending.get(String(id));
      if (!entry) return;
      pending.delete(String(id));
      clearTimeout(entry.timer);
      let data = null;
      try {
        data = body ? JSON.parse(body) : {};
      } catch (_) {
        data = { ok: false, error: String(body || "").slice(0, 300) || "Respons bukan JSON" };
      }
      entry.resolve({ status: Number(status) || 0, data });
    },
  };

  function nativeRequest(method, url, headers, body, timeoutMs) {
    return new Promise((resolve, reject) => {
      if (!hasNativeHttp) {
        reject(new Error("Jembatan HTTP native tidak tersedia"));
        return;
      }
      const id = "h" + ++seq;
      const timer = setTimeout(() => {
        if (pending.has(id)) {
          pending.delete(id);
          reject(new Error("Waktu permintaan habis"));
        }
      }, timeoutMs || 60000);
      pending.set(id, { resolve, reject, timer });
      try {
        Native.httpFetch(id, method, url, JSON.stringify(headers || {}), body == null ? "" : String(body));
      } catch (err) {
        pending.delete(id);
        clearTimeout(timer);
        reject(err);
      }
    });
  }

  async function request(method, url, options) {
    const opts = options || {};
    const headers = Object.assign({}, opts.headers || {});
    const timeoutMs = opts.timeout || 65000;
    let body = opts.body;
    if (body != null && typeof body !== "string") {
      body = JSON.stringify(body);
      if (!headers["Content-Type"]) headers["Content-Type"] = "application/json";
    }
    if (hasNativeHttp) {
      const result = await nativeRequest(method, absoluteUrl(url), headers, body, timeoutMs);
      if (opts.raw) return result;
      if (result.status < 200 || result.status >= 300) {
        const err = new Error((result.data && result.data.error) || ("HTTP " + result.status));
        err.status = result.status;
        err.data = result.data;
        throw err;
      }
      return result.data;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(absoluteUrl(url), {
        method,
        headers,
        body: body == null ? undefined : body,
        signal: controller.signal,
        cache: "no-store",
      });
      const text = await response.text();
      let data;
      try {
        data = text ? JSON.parse(text) : {};
      } catch (_) {
        data = { ok: false, error: text ? text.slice(0, 300) : "Respons kosong" };
      }
      if (opts.raw) return { status: response.status, data };
      if (!response.ok || (data && data.ok === false)) {
        const err = new Error((data && data.error) || ("HTTP " + response.status));
        err.status = response.status;
        err.data = data;
        throw err;
      }
      return data;
    } catch (err) {
      if (err && err.name === "AbortError") throw new Error("Waktu permintaan habis");
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function absoluteUrl(url) {
    if (/^https?:\/\//i.test(url)) return url;
    if (window.location.protocol === "file:") return url;
    return new URL(url, window.location.origin + "/").toString();
  }

  const API = {
    get standalone() {
      return standalone;
    },
    get native() {
      return hasNativeHttp;
    },

    async detect() {
      if (window.location.protocol === "file:" || window.JARVIS_STANDALONE) {
        standalone = true;
        return false;
      }
      try {
        const res = await request("GET", "/api/health", { timeout: 2800 });
        if (res && res.ok) {
          standalone = false;
          return true;
        }
      } catch (_) {
        /* server tidak tersedia */
      }
      standalone = true;
      return false;
    },

    async call(method, path, body, extra) {
      if (standalone) {
        const err = new Error("Mode mandiri tidak memakai API server");
        err.standalone = true;
        throw err;
      }
      const opts = Object.assign({ method }, extra || {});
      if (body !== undefined) opts.body = body;
      return request(method, path, opts);
    },

    health: () => API.call("GET", "/api/health"),
    state: () => API.call("GET", "/api/state"),
    system: () => API.call("GET", "/api/system"),
    weather: (force) => API.call("GET", "/api/weather" + (force ? "?force=1" : "")),
    searchCity: (q) => API.call("GET", "/api/weather/search?q=" + encodeURIComponent(q)),
    logs: (limit) => API.call("GET", "/api/logs?limit=" + (limit || 60)),
    exportData: () => API.call("GET", "/api/export"),
    importData: (payload) => API.call("POST", "/api/import", payload),

    chat: (text) => API.call("POST", "/api/chat", { text }),
    history: (limit) => API.call("GET", "/api/chat/history?limit=" + (limit || 80)),
    clearHistory: () => API.call("DELETE", "/api/chat/history"),
    clearChat: () => API.call("POST", "/api/chat/clear", {}),

    config: () => API.call("GET", "/api/config"),
    updateConfig: (patch) => API.call("POST", "/api/config", patch),
    resetConfig: () => API.call("POST", "/api/config/reset", {}),
    aiStatus: (force) => API.call("GET", "/api/ai/status" + (force ? "?force=1" : "")),
    aiTest: () => API.call("POST", "/api/ai/test", {}),

    devices: (force) => API.call("GET", "/api/devices" + (force ? "?force=1" : "")),
    toggleDevice: (id) => API.call("POST", "/api/devices/toggle", { id }),
    setDevice: (payload) => API.call("POST", "/api/devices/set", payload),
    addDevice: (payload) => API.call("POST", "/api/devices", payload),
    removeDevice: (id) => API.call("DELETE", "/api/devices/" + encodeURIComponent(id)),
    syncHA: () => API.call("POST", "/api/devices/sync", {}),

    reminders: () => API.call("GET", "/api/reminders"),
    addReminder: (payload) => API.call("POST", "/api/reminders", payload),
    removeReminder: (id) => API.call("DELETE", "/api/reminders/" + encodeURIComponent(id)),
    clearFiredReminders: () => API.call("POST", "/api/reminders/clear", {}),
    events: (after) => API.call("GET", "/api/events?after=" + (after || 0)),

    notes: () => API.call("GET", "/api/notes"),
    addNote: (text) => API.call("POST", "/api/notes", { text }),
    removeNote: (id) => API.call("DELETE", "/api/notes/" + encodeURIComponent(id)),

    facts: () => API.call("GET", "/api/facts"),
    addFact: (text) => API.call("POST", "/api/facts", { text }),
    removeFact: (index) => API.call("DELETE", "/api/facts/" + index),

    visionAnalyze: (payload) => API.call("POST", "/api/vision/analyze", payload),
    ttsServer: (text) => API.call("POST", "/api/tts", { text }),
  };

  window.JarvisNet = { request, nativeRequest };
  window.JarvisAPI = API;
})();
