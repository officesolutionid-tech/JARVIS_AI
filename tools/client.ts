/* JARVIS CLI — klien HTTP TypeScript tanpa dependensi untuk server lokal JARVIS AI.
 * Berjalan langsung dengan Node >= 22.6 (type stripping) / Node 24+.
 */

export interface JarvisClientOptions {
  baseUrl?: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export interface ApiErrorBody {
  ok?: boolean;
  error?: string;
}

export class JarvisApiError extends Error {
  status: number;
  payload: unknown;

  constructor(message: string, status: number, payload?: unknown) {
    super(message);
    this.name = "JarvisApiError";
    this.status = status;
    this.payload = payload;
  }
}

export interface Device {
  id: string;
  entity_id?: string;
  name: string;
  room?: string;
  type: string;
  on: boolean;
  level?: number | null;
  temperature?: number | null;
  source?: string;
  available?: boolean;
  aliases?: string[];
}

export interface Reminder {
  id: string;
  text: string;
  due: string;
  repeat?: string;
  fired?: boolean;
  fired_at?: string | null;
  created?: string;
}

export interface Note {
  id: string;
  text: string;
  at: string;
}

export interface ChatResult {
  ok: boolean;
  reply: string;
  intent?: string;
  source?: string;
  actions?: Array<Record<string, unknown>>;
  data?: Record<string, unknown>;
}

export interface DeviceListResult {
  ok: boolean;
  devices: Device[];
  source: string;
  error: string | null;
}

export interface AIStatus {
  mode: string;
  active: string;
  ollama: {
    available: boolean;
    url: string;
    models: string[];
    model: string | null;
    error: string | null;
  };
  openai: { configured: boolean; base: string; model: string };
  vision: { available: boolean; model: string | null };
}

export interface WeatherInfo {
  ok: boolean;
  city?: string;
  temperature?: number;
  feels_like?: number;
  humidity?: number;
  wind?: number;
  description?: string;
  icon?: string;
  min?: number;
  max?: number;
  rain_chance?: number;
  stale?: boolean;
  cached?: boolean;
  error?: string;
}

export class JarvisClient {
  readonly baseUrl: string;
  readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(options: JarvisClientOptions | string = {}) {
    const opts: JarvisClientOptions = typeof options === "string" ? { baseUrl: options } : options;
    this.baseUrl = (opts.baseUrl || process.env.JARVIS_URL || "http://127.0.0.1:8787").replace(/\/+$/, "");
    this.timeoutMs = opts.timeoutMs ?? 65000;
    this.fetchImpl = opts.fetchImpl ?? globalThis.fetch;
    if (typeof this.fetchImpl !== "function") {
      throw new Error("fetch tidak tersedia. Gunakan Node 18+ atau sediakan fetchImpl.");
    }
  }

  /** Permintaan HTTP mentah; mengembalikan { status, data }. */
  async request<T = unknown>(
    method: string,
    path: string,
    body?: unknown,
    options: { timeoutMs?: number; headers?: Record<string, string> } = {},
  ): Promise<{ status: number; data: T }> {
    const url = /^https?:\/\//i.test(path) ? path : this.baseUrl + path;
    const headers: Record<string, string> = { Accept: "application/json", ...(options.headers || {}) };
    let payload: string | undefined;
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
    const timeout = options.timeoutMs ?? this.timeoutMs;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    let response: Response;
    try {
      response = await this.fetchImpl(url, { method, headers, body: payload, signal: controller.signal });
    } catch (err) {
      clearTimeout(timer);
      const e = err as Error;
      if (e && e.name === "AbortError") {
        throw new JarvisApiError(`Waktu permintaan habis (${timeout} ms) untuk ${method} ${path}`, 0);
      }
      throw new JarvisApiError(
        `Tidak dapat terhubung ke server JARVIS di ${this.baseUrl}. Pastikan server.py berjalan. (${e?.message || e})`,
        0,
      );
    } finally {
      // timer juga dibersihkan setelah body selesai dibaca di bawah
    }
    try {
      const text = await response.text();
      let data: unknown = {};
      if (text) {
        try {
          data = JSON.parse(text);
        } catch {
          data = { ok: false, error: text.slice(0, 300) };
        }
      }
      return { status: response.status, data: data as T };
    } finally {
      clearTimeout(timer);
    }
  }

  /** Permintaan yang mengharapkan sukses (2xx dan ok !== false). */
  async api<T = Record<string, unknown>>(
    method: string,
    path: string,
    body?: unknown,
    options: { timeoutMs?: number; headers?: Record<string, string> } = {},
  ): Promise<T> {
    const { status, data } = await this.request<T & ApiErrorBody>(method, path, body, options);
    if (status < 200 || status >= 300 || (data && (data as ApiErrorBody).ok === false)) {
      const message = (data && (data as ApiErrorBody).error) || `HTTP ${status} untuk ${method} ${path}`;
      throw new JarvisApiError(message, status, data);
    }
    return data as T;
  }

  health() {
    return this.api<{ ok: boolean; app: string; version: string; time: string }>("GET", "/api/health", undefined, {
      timeoutMs: 5000,
    });
  }

  state() {
    return this.api<Record<string, unknown>>("GET", "/api/state");
  }

  system() {
    return this.api<{ ok: boolean; system: Record<string, any> }>("GET", "/api/system");
  }

  aiStatus(force = false) {
    return this.api<{ ok: boolean; ai: AIStatus }>("GET", `/api/ai/status${force ? "?force=1" : ""}`, undefined, {
      timeoutMs: 20000,
    });
  }

  aiTest() {
    return this.api<{ ok: boolean; result: { ok?: boolean; message?: string; error?: string; reply?: string } }>(
      "POST",
      "/api/ai/test",
      {},
      { timeoutMs: 70000 },
    );
  }

  weather(force = false) {
    return this.api<{ ok: boolean; weather: WeatherInfo }>("GET", `/api/weather${force ? "?force=1" : ""}`, undefined, {
      timeoutMs: 20000,
    });
  }

  chat(text: string) {
    return this.api<ChatResult>("POST", "/api/chat", { text });
  }

  history(limit = 50) {
    return this.api<{ ok: boolean; history: Array<{ role: string; text: string; at?: string; source?: string; intent?: string }> }>(
      "GET",
      `/api/chat/history?limit=${limit}`,
    );
  }

  clearHistory() {
    return this.api<{ ok: boolean }>("DELETE", "/api/chat/history");
  }

  devices(force = false) {
    return this.api<DeviceListResult>("GET", `/api/devices${force ? "?force=1" : ""}`);
  }

  toggleDevice(id: string) {
    return this.api<{ ok: boolean; device: Device; devices: Device[] }>("POST", "/api/devices/toggle", { id });
  }

  setDevice(payload: { id: string; on?: boolean; level?: number; temperature?: number }) {
    return this.api<{ ok: boolean; device: Device; devices: Device[] }>("POST", "/api/devices/set", payload);
  }

  addDevice(payload: { name: string; type: string; room?: string; aliases?: string[] }) {
    return this.api<{ ok: boolean; device: Device; devices: Device[] }>("POST", "/api/devices", payload);
  }

  removeDevice(id: string) {
    return this.api<{ ok: boolean; devices: Device[] }>("DELETE", `/api/devices/${encodeURIComponent(id)}`);
  }

  reminders() {
    return this.api<{ ok: boolean; reminders: Reminder[]; next: Reminder | null }>("GET", "/api/reminders");
  }

  addReminder(payload: { text: string; due: string; repeat?: string }) {
    return this.api<{ ok: boolean; reminder: Reminder; reminders: Reminder[] }>("POST", "/api/reminders", payload);
  }

  removeReminder(id: string) {
    return this.api<{ ok: boolean; reminders: Reminder[] }>("DELETE", `/api/reminders/${encodeURIComponent(id)}`);
  }

  notes() {
    return this.api<{ ok: boolean; notes: Note[] }>("GET", "/api/notes");
  }

  addNote(text: string) {
    return this.api<{ ok: boolean; note: Note; notes: Note[] }>("POST", "/api/notes", { text });
  }

  removeNote(id: string) {
    return this.api<{ ok: boolean; notes: Note[] }>("DELETE", `/api/notes/${encodeURIComponent(id)}`);
  }

  facts() {
    return this.api<{ ok: boolean; facts: string[] }>("GET", "/api/facts");
  }

  addFact(text: string) {
    return this.api<{ ok: boolean; facts: string[] }>("POST", "/api/facts", { text });
  }

  removeFact(index: number) {
    return this.api<{ ok: boolean; facts: string[] }>("DELETE", `/api/facts/${index}`);
  }

  config() {
    return this.api<{ ok: boolean; config: Record<string, any> }>("GET", "/api/config");
  }

  updateConfig(patch: Record<string, unknown>) {
    return this.api<{ ok: boolean; config: Record<string, any> }>("POST", "/api/config", patch);
  }

  logs(limit = 20) {
    return this.api<{ ok: boolean; logs: Array<{ at: string; kind: string; text: string }> }>(
      "GET",
      `/api/logs?limit=${limit}`,
    );
  }

  events(after = 0) {
    return this.api<{ ok: boolean; events: Array<Record<string, any>> }>("GET", `/api/events?after=${after}`);
  }

  visionAnalyze(payload: { image: string; session?: string; describe?: boolean; prompt?: string }) {
    return this.api<{ ok: boolean; result: Record<string, any> }>("POST", "/api/vision/analyze", payload, {
      timeoutMs: 70000,
    });
  }

  exportData() {
    return this.api<Record<string, unknown>>("GET", "/api/export");
  }

  importData(payload: Record<string, unknown>) {
    return this.api<{ ok: boolean }>("POST", "/api/import", payload);
  }
}
