#!/usr/bin/env python3
"""Server HTTP JARVIS AI — API JSON + antarmuka web statis."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from jarvis import __app_name__, __version__
from jarvis.app import APP_DIR, JarvisApp

MAX_BODY = 14 * 1024 * 1024
API_PREFIX = "/api/"

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class JarvisHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_handler(app: JarvisApp, verbose: bool = False):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"JARVIS/{__version__}"
        protocol_version = "HTTP/1.1"

        # ------------------------------------------------------------- logging
        def log_message(self, fmt: str, *args: Any) -> None:
            if verbose:
                sys.stderr.write(
                    "%s - - [%s] %s\n"
                    % (self.address_string(), self.log_date_time_string(), fmt % args)
                )

        # ------------------------------------------------------------- helpers
        def _send(
            self,
            status: int,
            body: bytes,
            content_type: str,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def _json(self, status: int, payload: Any, extra_headers: dict[str, str] | None = None) -> None:
            self._send(status, _json_bytes(payload), "application/json; charset=utf-8", extra_headers)

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"ok": False, "error": message})

        def _read_json(self) -> dict[str, Any]:
            raw_length = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_length)
            except ValueError:
                raise ValueError("Content-Length tidak valid")
            if length < 0 or length > MAX_BODY:
                raise ValueError("Permintaan terlalu besar")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise ValueError("Body harus JSON yang valid") from exc
            if not isinstance(payload, dict):
                raise ValueError("Body JSON harus berupa objek")
            return payload

        def _query(self) -> dict[str, list[str]]:
            return urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)

        # ------------------------------------------------------------- static
        def _serve_static(self, path: str) -> bool:
            clean = urllib.parse.unquote(path.split("?", 1)[0])
            if clean in ("", "/"):
                clean = "/index.html"
            if clean == "/favicon.ico" and not (APP_DIR / "favicon.ico").is_file():
                clean = "/assets/icon.svg"
            relative = clean.lstrip("/")
            candidate = (APP_DIR / relative).resolve()
            try:
                if not candidate.is_relative_to(APP_DIR.resolve()):
                    self._error(403, "Akses ditolak")
                    return True
            except AttributeError:  # Python < 3.9
                if not str(candidate).startswith(str(APP_DIR.resolve()) + os.sep):
                    self._error(403, "Akses ditolak")
                    return True
            if not candidate.is_file():
                return False
            try:
                body = candidate.read_bytes()
            except OSError:
                self._error(404, "Berkas tidak ditemukan")
                return True
            content_type = MIME_TYPES.get(candidate.suffix.lower())
            if content_type is None:
                content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
            headers = {}
            if candidate.name in {"sw.js", "index.html", "manifest.webmanifest"}:
                headers["Service-Worker-Allowed"] = "/"
            self._send(200, body, content_type, headers)
            return True

        # -------------------------------------------------------------- routes
        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Allow", "GET, POST, DELETE, OPTIONS, HEAD")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_HEAD(self) -> None:  # noqa: N802
            self.do_GET()

        def do_GET(self) -> None:  # noqa: N802
            try:
                self._dispatch_get()
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self._error(500, f"Kesalahan server: {exc}")

        def do_POST(self) -> None:  # noqa: N802
            try:
                self._dispatch_post()
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self._error(500, f"Kesalahan server: {exc}")

        def do_DELETE(self) -> None:  # noqa: N802
            try:
                self._dispatch_delete()
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self._error(500, f"Kesalahan server: {exc}")

        # ---------------------------------------------------------------- GET
        def _dispatch_get(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            query = self._query()

            if not path.startswith(API_PREFIX):
                if self._serve_static(path):
                    return
                self._error(404, "Halaman tidak ditemukan")
                return

            if path == "/api/health":
                self._json(
                    200,
                    {
                        "ok": True,
                        "app": __app_name__,
                        "version": __version__,
                        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        "standalone": False,
                    },
                )
                return

            if path == "/api/state":
                self._json(200, app.state())
                return

            if path == "/api/system":
                self._json(200, {"ok": True, "system": app.system.snapshot()})
                return

            if path == "/api/config":
                self._json(200, {"ok": True, "config": app.config.public()})
                return

            if path == "/api/ai/status":
                force = query.get("force", ["0"])[0] in {"1", "true", "yes"}
                self._json(200, {"ok": True, "ai": app.ai.status(force=force, probe=True)})
                return

            if path == "/api/chat/history":
                try:
                    limit = max(1, min(500, int(query.get("limit", ["80"])[0])))
                except ValueError:
                    limit = 80
                self._json(200, {"ok": True, "history": app.history(limit)})
                return

            if path == "/api/devices":
                force = query.get("force", ["0"])[0] in {"1", "true", "yes"}
                devices = app.devices(force=force)
                self._json(
                    200,
                    {
                        "ok": True,
                        "devices": devices,
                        "source": app.smarthome.source(),
                        "error": app.smarthome.last_error,
                    },
                )
                return

            if path == "/api/reminders":
                self._json(
                    200,
                    {
                        "ok": True,
                        "reminders": app.reminders(include_fired=True),
                        "next": app.scheduler.next_due(),
                    },
                )
                return

            if path == "/api/notes":
                self._json(200, {"ok": True, "notes": app.notes()})
                return

            if path == "/api/facts":
                self._json(200, {"ok": True, "facts": app.facts()})
                return

            if path == "/api/events":
                try:
                    after = int(query.get("after", ["0"])[0])
                except ValueError:
                    after = 0
                self._json(200, {"ok": True, "events": app.scheduler.events(after)})
                return

            if path == "/api/weather":
                force = query.get("force", ["0"])[0] in {"1", "true", "yes"}
                self._json(200, {"ok": True, "weather": app.weather.current(force=force)})
                return

            if path == "/api/weather/search":
                q = (query.get("q", [""])[0] or "").strip()
                self._json(200, {"ok": True, "results": app.weather.search_city(q)})
                return

            if path == "/api/logs":
                try:
                    limit = max(1, min(500, int(query.get("limit", ["80"])[0])))
                except ValueError:
                    limit = 80
                self._json(200, {"ok": True, "logs": app.logs(limit)})
                return

            if path == "/api/export":
                payload = app.export_data()
                body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
                self._send(
                    200,
                    body,
                    "application/json; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="jarvis-backup.json"'},
                )
                return

            self._error(404, "Endpoint tidak ditemukan")

        # --------------------------------------------------------------- POST
        def _dispatch_post(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            try:
                payload = self._read_json()
            except ValueError as exc:
                self._error(400, str(exc))
                return

            if path == "/api/chat":
                text = str(payload.get("text", "")).strip()
                if not text:
                    self._error(400, "Teks percakapan kosong")
                    return
                if len(text) > 4000:
                    self._error(413, "Teks terlalu panjang (maksimal 4000 karakter)")
                    return
                result = app.chat(text)
                self._json(200, {"ok": True, **result})
                return

            if path == "/api/chat/clear":
                app.clear_history()
                self._json(200, {"ok": True})
                return

            if path == "/api/config":
                try:
                    public = app.update_config(payload)
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, {"ok": True, "config": public})
                return

            if path == "/api/config/reset":
                self._json(200, {"ok": True, "config": app.reset_config()})
                return

            if path == "/api/ai/test":
                result = app.ai.test()
                self._json(200, {"ok": bool(result.get("ok")), "result": result})
                return

            if path == "/api/vision/analyze":
                image = payload.get("image")
                if not isinstance(image, str) or not image:
                    self._error(400, "Gambar kosong")
                    return
                if len(image) > MAX_BODY:
                    self._error(413, "Gambar terlalu besar")
                    return
                result = app.analyze_image(
                    image,
                    session=str(payload.get("session", ""))[:80],
                    describe=bool(payload.get("describe", False)),
                    prompt=str(payload.get("prompt", ""))[:1000],
                )
                self._json(200, {"ok": bool(result.get("ok")), "result": result})
                return

            if path == "/api/devices":
                name = str(payload.get("name", "")).strip()
                aliases = payload.get("aliases") or []
                if isinstance(aliases, str):
                    aliases = [part.strip() for part in aliases.split(",") if part.strip()]
                try:
                    device = app.smarthome.add_device(
                        name,
                        device_type=str(payload.get("type", "switch")),
                        room=str(payload.get("room", "")),
                        aliases=list(aliases)[:10] if isinstance(aliases, list) else [],
                    )
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, {"ok": True, "device": device, "devices": app.devices()})
                return

            if path == "/api/devices/toggle":
                device_id = str(payload.get("id", ""))
                device = app.smarthome.toggle(device_id)
                if device is None:
                    self._error(404, "Perangkat tidak ditemukan")
                    return
                self._json(200, {"ok": True, "device": device, "devices": app.devices()})
                return

            if path == "/api/devices/set":
                device_id = str(payload.get("id", ""))
                target = None
                for device in app.devices():
                    if device.get("id") == device_id or device.get("entity_id") == device_id:
                        target = device
                        break
                if target is None:
                    self._error(404, "Perangkat tidak ditemukan")
                    return
                on = payload.get("on")
                level = payload.get("level")
                temperature = payload.get("temperature")
                try:
                    updated = app.smarthome.set_device(
                        target,
                        on=bool(on) if on is not None else None,
                        level=int(level) if level is not None else None,
                        temperature=float(temperature) if temperature is not None else None,
                    )
                except (ValueError, RuntimeError) as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, {"ok": True, "device": updated, "devices": app.devices()})
                return

            if path == "/api/devices/sync":
                result = app.smarthome.sync(force=True)
                self._json(200, {"ok": bool(result.get("ok")), **result, "devices": app.devices()})
                return

            if path == "/api/reminders":
                text = str(payload.get("text", "Pengingat")).strip()
                due = str(payload.get("due", "")).strip()
                repeat = str(payload.get("repeat", "none"))
                if not due:
                    self._error(400, "Waktu pengingat wajib diisi")
                    return
                try:
                    reminder = app.add_reminder(text, due, repeat=repeat)
                except (ValueError, TypeError) as exc:
                    self._error(400, f"Waktu pengingat tidak valid: {exc}")
                    return
                self._json(200, {"ok": True, "reminder": reminder, "reminders": app.reminders()})
                return

            if path == "/api/reminders/clear":
                removed = app.scheduler.clear_fired()
                self._json(200, {"ok": True, "removed": removed, "reminders": app.reminders()})
                return

            if path == "/api/notes":
                try:
                    note = app.add_note(str(payload.get("text", "")))
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, {"ok": True, "note": note, "notes": app.notes()})
                return

            if path == "/api/facts":
                try:
                    facts = app.add_fact(str(payload.get("text", "")))
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, {"ok": True, "facts": facts})
                return

            if path == "/api/tts":
                text = str(payload.get("text", "")).strip()
                if not text:
                    self._error(400, "Teks kosong")
                    return
                engine = None
                for name in ("termux-tts-speak", "espeak-ng", "espeak", "say"):
                    if shutil.which(name):
                        engine = name
                        break
                if not engine:
                    self._json(
                        501,
                        {
                            "ok": False,
                            "error": "TTS server tidak tersedia. Browser akan memakai suara bawaan.",
                        },
                    )
                    return
                try:
                    subprocess.run(
                        [engine, text[:800]],
                        capture_output=True,
                        timeout=20,
                        check=False,
                    )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    self._error(500, f"TTS gagal: {exc}")
                    return
                self._json(200, {"ok": True, "engine": engine})
                return

            if path == "/api/import":
                try:
                    result = app.import_data(payload)
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json(200, result)
                return

            self._error(404, "Endpoint tidak ditemukan")

        # ------------------------------------------------------------- DELETE
        def _dispatch_delete(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            if path == "/api/chat/history":
                app.clear_history()
                self._json(200, {"ok": True})
                return
            if path.startswith("/api/reminders/"):
                reminder_id = path.rsplit("/", 1)[-1]
                if app.remove_reminder(reminder_id):
                    self._json(200, {"ok": True, "reminders": app.reminders()})
                else:
                    self._error(404, "Pengingat tidak ditemukan")
                return
            if path.startswith("/api/notes/"):
                note_id = path.rsplit("/", 1)[-1]
                if app.remove_note(note_id):
                    self._json(200, {"ok": True, "notes": app.notes()})
                else:
                    self._error(404, "Catatan tidak ditemukan")
                return
            if path.startswith("/api/facts/"):
                try:
                    index = int(path.rsplit("/", 1)[-1])
                except ValueError:
                    self._error(400, "Indeks memori tidak valid")
                    return
                self._json(200, {"ok": True, "facts": app.remove_fact(index)})
                return
            if path.startswith("/api/devices/"):
                device_id = path.rsplit("/", 1)[-1]
                if app.smarthome.remove_device(device_id):
                    self._json(200, {"ok": True, "devices": app.devices()})
                else:
                    self._error(404, "Perangkat tidak ditemukan atau berasal dari Home Assistant")
                return
            self._error(404, "Endpoint tidak ditemukan")

    return Handler


def _banner(host: str, port: int, app: JarvisApp) -> str:
    shown = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    lines = [
        "",
        "  ╔══════════════════════════════════════════════════════════╗",
        "  ║                 J A R V I S   A I                        ║",
        "  ║        Just A Rather Very Intelligent System             ║",
        "  ╚══════════════════════════════════════════════════════════╝",
        f"  Versi   : {__version__}",
        f"  Alamat  : http://{shown}:{port}/",
        f"  Data    : {app.data_dir}",
        f"  Mode AI : {app.config.get('ai.mode', 'auto')}",
        "  Berhenti: Ctrl+C",
        "",
    ]
    return "\n".join(lines)


def _open_browser(url: str) -> None:
    time.sleep(1.2)
    if shutil.which("termux-open-url"):
        try:
            subprocess.run(["termux-open-url", url], capture_output=True, timeout=10, check=False)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JARVIS AI — asisten pribadi lokal")
    parser.add_argument("--host", default=os.environ.get("JARVIS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("JARVIS_PORT", "8787")))
    parser.add_argument("--data", default=None, help="Folder data (default: ./data)")
    parser.add_argument("--open", action="store_true", help="Buka browser otomatis")
    parser.add_argument("--verbose", action="store_true", help="Log setiap permintaan HTTP")
    args = parser.parse_args(argv)

    app = JarvisApp(args.data)
    app.start()
    handler = make_handler(app, verbose=args.verbose)
    try:
        server = JarvisHTTPServer((args.host, args.port), handler)
    except OSError as exc:
        print(f"Tidak bisa membuka port {args.port}: {exc}", file=sys.stderr)
        app.stop()
        return 1

    print(_banner(args.host, args.port, app))
    if args.open:
        threading.Thread(
            target=_open_browser,
            args=(f"http://127.0.0.1:{args.port}/",),
            daemon=True,
        ).start()

    def _stop(_signum=None, _frame=None):
        threading.Thread(target=server.shutdown, daemon=True).start()

    try:
        signal.signal(signal.SIGTERM, _stop)
    except (ValueError, OSError):
        pass

    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.stop()
        print("\nJARVIS berhenti. Sampai jumpa, Tuan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
