/* Tes klien HTTP dan CLI JARVIS (TypeScript, tanpa dependensi).
 *
 * Jalankan:  node --test tools/tests/
 */
import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { fileURLToPath } from "node:url";
import path from "node:path";

import { JarvisApiError, JarvisClient } from "../client.ts";

interface CapturedRequest {
  method: string;
  url: string;
  headers: http.IncomingHttpHeaders;
  body: string;
}

interface MockServer {
  url: string;
  requests: CapturedRequest[];
  close: () => Promise<void>;
}

type Handler = (req: CapturedRequest, res: http.ServerResponse) => void;

async function startServer(handler: Handler): Promise<MockServer> {
  const requests: CapturedRequest[] = [];
  const server = http.createServer((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      const captured: CapturedRequest = {
        method: req.method || "GET",
        url: req.url || "/",
        headers: req.headers,
        body: Buffer.concat(chunks).toString("utf8"),
      };
      requests.push(captured);
      handler(captured, res);
    });
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("Server uji gagal mendapatkan port");
  return {
    url: `http://127.0.0.1:${address.port}`,
    requests,
    close: () =>
      new Promise<void>((resolve, reject) => {
        server.close((err) => (err ? reject(err) : resolve()));
      }),
  };
}

function json(res: http.ServerResponse, status: number, payload: unknown): void {
  const body = JSON.stringify(payload);
  res.writeHead(status, { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(body) });
  res.end(body);
}

const toolsDir = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

function runCli(args: string[]): Promise<{ code: number | null; stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [path.join(toolsDir, "jarvis.ts"), ...args], {
      cwd: toolsDir,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", (chunk: string) => (stdout += chunk));
    child.stderr.setEncoding("utf8").on("data", (chunk: string) => (stderr += chunk));
    child.on("error", reject);
    child.on("close", (code) => resolve({ code, stdout, stderr }));
  });
}

test("health memanggil /api/health dan mengurai JSON", async () => {
  const server = await startServer((_req, res) =>
    json(res, 200, { ok: true, app: "JARVIS AI", version: "1.0.0", time: "2026-01-01T00:00:00Z" }),
  );
  try {
    const client = new JarvisClient(server.url);
    const res = await client.health();
    assert.equal(res.app, "JARVIS AI");
    assert.equal(res.version, "1.0.0");
    assert.equal(server.requests.length, 1);
    assert.equal(server.requests[0].method, "GET");
    assert.equal(server.requests[0].url, "/api/health");
  } finally {
    await server.close();
  }
});

test("baseUrl tanpa garis miring akhir dan env JARVIS_URL", async () => {
  const server = await startServer((_req, res) => json(res, 200, { ok: true }));
  try {
    const client = new JarvisClient({ baseUrl: `${server.url}///` });
    assert.equal(client.baseUrl, server.url);
    await client.request("GET", "/api/health");
    assert.equal(server.requests[0].url, "/api/health");

    const old = process.env.JARVIS_URL;
    process.env.JARVIS_URL = server.url;
    try {
      assert.equal(new JarvisClient().baseUrl, server.url);
    } finally {
      if (old === undefined) delete process.env.JARVIS_URL;
      else process.env.JARVIS_URL = old;
    }
  } finally {
    await server.close();
  }
});

test("respons error JSON dilempar sebagai JarvisApiError", async () => {
  const server = await startServer((_req, res) => json(res, 400, { ok: false, error: "Perangkat tidak ditemukan" }));
  try {
    const client = new JarvisClient(server.url);
    await assert.rejects(client.chat("halo"), (err: unknown) => {
      assert.ok(err instanceof JarvisApiError);
      assert.equal(err.status, 400);
      assert.match(err.message, /Perangkat tidak ditemukan/);
      return true;
    });
  } finally {
    await server.close();
  }
});

test("respons non-JSON tetap menghasilkan pesan kesalahan", async () => {
  const server = await startServer((_req, res) => {
    res.writeHead(502, { "Content-Type": "text/plain" });
    res.end("bad gateway dari proxy");
  });
  try {
    const client = new JarvisClient(server.url);
    await assert.rejects(client.health(), (err: unknown) => {
      assert.ok(err instanceof JarvisApiError);
      assert.equal(err.status, 502);
      assert.match(err.message, /bad gateway/);
      return true;
    });
  } finally {
    await server.close();
  }
});

test("api() menerima payload ok=false meski status 200", async () => {
  const server = await startServer((_req, res) => json(res, 200, { ok: false, error: "AI sedang sibuk" }));
  try {
    const client = new JarvisClient(server.url);
    await assert.rejects(client.state(), /AI sedang sibuk/);
  } finally {
    await server.close();
  }
});

test("devices(force) menambahkan query ?force=1", async () => {
  const server = await startServer((_req, res) =>
    json(res, 200, { ok: true, devices: [], source: "demo", error: null }),
  );
  try {
    const client = new JarvisClient(server.url);
    const res = await client.devices(true);
    assert.equal(res.source, "demo");
    assert.equal(server.requests[0].url, "/api/devices?force=1");
  } finally {
    await server.close();
  }
});

test("setDevice mengirim JSON dengan Content-Type", async () => {
  const server = await startServer((_req, res) =>
    json(res, 200, {
      ok: true,
      device: { id: "d1", name: "Lampu", type: "light", on: true, level: 55 },
      devices: [],
    }),
  );
  try {
    const client = new JarvisClient(server.url);
    const res = await client.setDevice({ id: "d1", on: true, level: 55 });
    assert.equal(res.device.level, 55);
    const req = server.requests[0];
    assert.equal(req.method, "POST");
    assert.equal(req.url, "/api/devices/set");
    assert.match(String(req.headers["content-type"]), /application\/json/);
    assert.deepEqual(JSON.parse(req.body), { id: "d1", on: true, level: 55 });
  } finally {
    await server.close();
  }
});

test("addReminder mengirim teks, due, dan repeat", async () => {
  const server = await startServer((_req, res) =>
    json(res, 200, {
      ok: true,
      reminder: { id: "r1", text: "minum obat", due: "2026-01-01T10:00:00.000Z", repeat: "daily" },
      reminders: [],
    }),
  );
  try {
    const client = new JarvisClient(server.url);
    await client.addReminder({ text: "minum obat", due: "2026-01-01T10:00:00.000Z", repeat: "daily" });
    assert.deepEqual(JSON.parse(server.requests[0].body), {
      text: "minum obat",
      due: "2026-01-01T10:00:00.000Z",
      repeat: "daily",
    });
  } finally {
    await server.close();
  }
});

test("removeDevice/removeNote melakukan URL-encode id", async () => {
  const server = await startServer((_req, res) => json(res, 200, { ok: true, devices: [], notes: [] }));
  try {
    const client = new JarvisClient(server.url);
    await client.removeDevice("lampu/ruang tamu");
    await client.removeNote("catatan#1");
    assert.equal(server.requests[0].url, "/api/devices/lampu%2Fruang%20tamu");
    assert.equal(server.requests[1].url, "/api/notes/catatan%231");
  } finally {
    await server.close();
  }
});

test("timeout menghasilkan JarvisApiError status 0", async () => {
  const server = await startServer((_req, res) => {
    setTimeout(() => json(res, 200, { ok: true }), 300);
  });
  try {
    const client = new JarvisClient({ baseUrl: server.url, timeoutMs: 60 });
    await assert.rejects(client.state(), (err: unknown) => {
      assert.ok(err instanceof JarvisApiError);
      assert.equal(err.status, 0);
      assert.match(err.message, /Waktu permintaan habis/);
      return true;
    });
  } finally {
    await server.close();
  }
});

test("koneksi ditolak memberi pesan server.py", async () => {
  const server = await startServer((_req, res) => json(res, 200, { ok: true }));
  const url = server.url;
  await server.close();
  const client = new JarvisClient({ baseUrl: url, timeoutMs: 2000 });
  await assert.rejects(client.health(), (err: unknown) => {
    assert.ok(err instanceof JarvisApiError);
    assert.equal(err.status, 0);
    assert.match(err.message, /server\.py/);
    return true;
  });
});

test("CLI health --json mencetak payload server", async () => {
  const server = await startServer((_req, res) =>
    json(res, 200, { ok: true, app: "JARVIS AI", version: "1.0.0", time: "2026-01-01T00:00:00Z" }),
  );
  try {
    const out = await runCli(["health", "--url", server.url, "--json"]);
    assert.equal(out.code, 0, out.stderr);
    const parsed = JSON.parse(out.stdout);
    assert.equal(parsed.app, "JARVIS AI");
    assert.equal(server.requests[0].url, "/api/health");
  } finally {
    await server.close();
  }
});

test("CLI ask mencetak balasan JARVIS", async () => {
  const server = await startServer((req, res) => {
    assert.equal(req.url, "/api/chat");
    assert.deepEqual(JSON.parse(req.body), { text: "berapa 2 tambah 3" });
    json(res, 200, { ok: true, reply: "2 + 3 = 5.", intent: "math", source: "offline", actions: [] });
  });
  try {
    const out = await runCli(["ask", "berapa", "2", "tambah", "3", "--url", server.url]);
    assert.equal(out.code, 0, out.stderr);
    assert.match(out.stdout, /2 \+ 3 = 5\./);
    assert.match(out.stdout, /math/);
  } finally {
    await server.close();
  }
});

test("CLI melaporkan kesalahan dengan kode keluar 1", async () => {
  const server = await startServer((_req, res) => json(res, 404, { ok: false, error: "tidak ada" }));
  try {
    const out = await runCli(["devices", "--url", server.url, "--json"]);
    assert.equal(out.code, 1);
    const parsed = JSON.parse(out.stdout);
    assert.equal(parsed.ok, false);
    assert.match(parsed.error, /tidak ada/);
  } finally {
    await server.close();
  }
});
