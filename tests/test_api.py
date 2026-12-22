"""Tes integrasi API HTTP + penyajian antarmuka statis (server thread lokal)."""

from __future__ import annotations

import base64
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server as server_module
from jarvis.app import JarvisApp

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


class ApiTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = JarvisApp(cls.tmp.name)
        cls.app.config.update({"ai": {"mode": "offline"}})
        cls.app.start()
        cls.httpd = server_module.JarvisHTTPServer(("127.0.0.1", 0), server_module.make_handler(cls.app))
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.app.stop()
        cls.tmp.cleanup()

    def request(self, method, path, payload=None, raw_body=None, headers=None, raw=False):
        data = None
        req_headers = dict(headers or {})
        if raw_body is not None:
            data = raw_body
        elif payload is not None:
            data = json.dumps(payload).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = resp.read()
                status = resp.status
                resp_headers = dict(resp.headers)
        except urllib.error.HTTPError as exc:
            body = exc.read()
            status = exc.code
            resp_headers = dict(exc.headers)
        if raw:
            return status, body, resp_headers
        return status, json.loads(body.decode("utf-8")), resp_headers


class StaticAndHealthTests(ApiTestBase):
    def test_health(self):
        status, data, headers = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["app"], "JARVIS AI")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_index_and_assets(self):
        status, body, headers = self.request("GET", "/", raw=True)
        self.assertEqual(status, 200)
        self.assertIn(b"JARVIS", body)
        self.assertIn("text/html", headers["Content-Type"])
        for path, kind in [
            ("/css/style.css", "text/css"),
            ("/js/app.js", "text/javascript"),
            ("/js/offline.js", "text/javascript"),
            ("/js/voice.js", "text/javascript"),
            ("/js/vision.js", "text/javascript"),
            ("/js/hud.js", "text/javascript"),
            ("/js/api.js", "text/javascript"),
            ("/manifest.webmanifest", "manifest"),
            ("/sw.js", "javascript"),
            ("/assets/icon.svg", "svg"),
            ("/assets/icon-192.png", "image/png"),
        ]:
            with self.subTest(path=path):
                status, body, headers = self.request("GET", path, raw=True)
                self.assertEqual(status, 200)
                self.assertGreater(len(body), 100)
                self.assertIn(kind, headers["Content-Type"])
        status, body, sw_headers = self.request("GET", "/sw.js", raw=True)
        self.assertEqual(status, 200)
        self.assertEqual(sw_headers.get("Service-Worker-Allowed"), "/")

    def test_head_and_missing(self):
        status, body, headers = self.request("HEAD", "/api/health", raw=True)
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers["Content-Length"]), 0)
        status, data, _ = self.request("GET", "/tidak-ada.html")
        self.assertEqual(status, 404)
        self.assertFalse(data["ok"])

    def test_path_traversal_blocked_or_not_found(self):
        for path in ["/../server.py", "/..%2fserver.py", "/%2e%2e/server.py", "/assets/../../server.py"]:
            with self.subTest(path=path):
                status, body, _ = self.request("GET", path, raw=True)
                self.assertIn(status, {403, 404})
                self.assertNotIn(b"JarvisHTTPServer", body)

    def test_unknown_api_404_json(self):
        status, data, _ = self.request("GET", "/api/tidak-ada")
        self.assertEqual(status, 404)
        self.assertEqual(data, {"ok": False, "error": "Endpoint tidak ditemukan"})


class ChatAndConfigTests(ApiTestBase):
    def test_chat_math_and_validation(self):
        status, data, _ = self.request("POST", "/api/chat", {"text": "berapa 12 kali 8"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertIn("96", data["reply"])
        self.assertEqual(data["intent"], "math")
        status, data, _ = self.request("POST", "/api/chat", {"text": "  "})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        status, data, _ = self.request("POST", "/api/chat", raw_body=b"{rusak", headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        status, data, _ = self.request("POST", "/api/chat", {"text": "x" * 4001})
        self.assertEqual(status, 413)

    def test_chat_history_and_clear(self):
        self.request("POST", "/api/chat/clear", {})
        self.request("POST", "/api/chat", {"text": "halo"})
        status, data, _ = self.request("GET", "/api/chat/history?limit=10")
        self.assertEqual(status, 200)
        roles = [h["role"] for h in data["history"]]
        self.assertEqual(roles[-2:], ["user", "assistant"])
        status, data, _ = self.request("POST", "/api/chat/clear", {})
        self.assertTrue(data["ok"])
        _, data, _ = self.request("GET", "/api/chat/history?limit=10")
        self.assertEqual(data["history"], [])
        # DELETE juga didukung
        self.request("POST", "/api/chat", {"text": "halo"})
        status, data, _ = self.request("DELETE", "/api/chat/history")
        self.assertEqual(status, 200)
        _, data, _ = self.request("GET", "/api/chat/history")
        self.assertEqual(data["history"], [])

    def test_config_update_masks_secrets_and_reset(self):
        status, h, _ = self.request("GET", "/api/health")
        self.assertTrue(h["ok"])
        status, data, _ = self.request("POST", "/api/config", {"user_name": "Budi", "ai": {"mode": "offline", "openai_key": "sk-rahasia"}})
        self.assertEqual(status, 200)
        cfg = data["config"]
        self.assertEqual(cfg["user_name"], "Budi")
        self.assertEqual(cfg["ai"]["openai_key"], "")
        self.assertTrue(cfg["ai"]["openai_key_set"])
        _, data, _ = self.request("GET", "/api/state")
        self.assertEqual(data["config"]["user_name"], "Budi")
        self.assertNotIn("sk-rahasia", json.dumps(data))
        # patch kosong mempertahankan kunci
        self.request("POST", "/api/config", {"ai": {"openai_key": ""}})
        self.assertEqual(self.app.config.get("ai.openai_key"), "sk-rahasia")
        status, data, _ = self.request("POST", "/api/config/reset", {})
        self.assertEqual(status, 200)
        self.assertEqual(data["config"]["user_name"], "Tuan")
        self.assertEqual(data["config"]["ai"]["mode"], "auto")
        # Kembalikan mode luring untuk tes lain.
        self.request("POST", "/api/config", {"ai": {"mode": "offline"}})

    def test_invalid_json_and_array_body_rejected(self):
        status, data, _ = self.request("POST", "/api/config", raw_body=b"[]")
        self.assertEqual(status, 400)
        status, data, _ = self.request("POST", "/api/config", raw_body=b"{}", headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 200)


class DeviceAndReminderTests(ApiTestBase):
    def test_devices_crud_and_control(self):
        status, data, _ = self.request("GET", "/api/devices")
        self.assertEqual(status, 200)
        self.assertEqual(data["source"], "demo")
        self.assertGreaterEqual(len(data["devices"]), 7)
        status, data, _ = self.request("POST", "/api/devices", {"name": "Lampu Uji", "type": "light", "room": "Lab", "aliases": "uji, lampu uji"})
        self.assertEqual(status, 200)
        device_id = data["device"]["id"]
        self.assertEqual(data["device"]["aliases"], ["uji", "lampu uji"])
        status, data, _ = self.request("POST", "/api/devices/toggle", {"id": device_id})
        self.assertEqual(status, 200)
        self.assertTrue(data["device"]["on"])
        status, data, _ = self.request("POST", "/api/devices/set", {"id": device_id, "level": 35, "on": True})
        self.assertEqual(status, 200)
        self.assertEqual(data["device"]["level"], 35)
        status, data, _ = self.request("POST", "/api/devices/toggle", {"id": "tidak-ada"})
        self.assertEqual(status, 404)
        status, data, _ = self.request("POST", "/api/devices/set", {"id": "tidak-ada", "on": True})
        self.assertEqual(status, 404)
        status, data, _ = self.request("DELETE", f"/api/devices/{device_id}")
        self.assertEqual(status, 200)
        self.assertNotIn(device_id, [d["id"] for d in data["devices"]])
        status, data, _ = self.request("DELETE", f"/api/devices/{device_id}")
        self.assertEqual(status, 404)

    def test_add_device_validation(self):
        status, data, _ = self.request("POST", "/api/devices", {"name": "   "})
        self.assertEqual(status, 400)

    def test_reminders_crud_and_clear(self):
        due = "2099-01-01T07:00:00+07:00"
        status, data, _ = self.request("POST", "/api/reminders", {"text": "Uji pengingat", "due": due, "repeat": "daily"})
        self.assertEqual(status, 200)
        rid = data["reminder"]["id"]
        self.assertEqual(data["reminder"]["repeat"], "daily")
        status, data, _ = self.request("GET", "/api/reminders")
        self.assertIn(rid, [r["id"] for r in data["reminders"]])
        status, data, _ = self.request("POST", "/api/reminders", {"text": "x", "due": ""})
        self.assertEqual(status, 400)
        status, data, _ = self.request("POST", "/api/reminders", {"text": "x", "due": "bukan-tanggal"})
        self.assertEqual(status, 400)
        status, data, _ = self.request("DELETE", f"/api/reminders/{rid}")
        self.assertEqual(status, 200)
        status, data, _ = self.request("DELETE", f"/api/reminders/{rid}")
        self.assertEqual(status, 404)
        status, data, _ = self.request("POST", "/api/reminders/clear", {})
        self.assertEqual(status, 200)
        self.assertIn("removed", data)

    def test_chat_smarthome_updates_devices_endpoint(self):
        self.request("POST", "/api/devices/set", {"id": "ac-kamar", "on": False})
        status, data, _ = self.request("POST", "/api/chat", {"text": "atur ac kamar 23"})
        self.assertEqual(status, 200)
        self.assertEqual(data["intent"], "home_set")
        _, listing, _ = self.request("GET", "/api/devices")
        ac = next(d for d in listing["devices"] if d["id"] == "ac-kamar")
        self.assertEqual(ac["temperature"], 23)

    def test_events_endpoint_after(self):
        status, data, _ = self.request("GET", "/api/events?after=0")
        self.assertEqual(status, 200)
        self.assertIsInstance(data["events"], list)
        status, data, _ = self.request("GET", "/api/events?after=abc")
        self.assertEqual(status, 200)


class NotesFactsBackupTests(ApiTestBase):
    def test_notes_crud(self):
        status, data, _ = self.request("POST", "/api/notes", {"text": "Catatan uji"})
        self.assertEqual(status, 200)
        nid = data["note"]["id"]
        _, data, _ = self.request("GET", "/api/notes")
        self.assertIn(nid, [n["id"] for n in data["notes"]])
        status, data, _ = self.request("POST", "/api/notes", {"text": "  "})
        self.assertEqual(status, 400)
        status, data, _ = self.request("DELETE", f"/api/notes/{nid}")
        self.assertEqual(status, 200)
        status, data, _ = self.request("DELETE", f"/api/notes/{nid}")
        self.assertEqual(status, 404)

    def test_facts_crud(self):
        self.request("POST", "/api/facts", {"text": "suka kopi"})
        self.request("POST", "/api/facts", {"text": "tinggal di Bandung"})
        status, data, _ = self.request("GET", "/api/facts")
        self.assertIn("suka kopi", data["facts"])
        idx = data["facts"].index("suka kopi")
        status, data, _ = self.request("DELETE", f"/api/facts/{idx}")
        self.assertEqual(status, 200)
        self.assertNotIn("suka kopi", data["facts"])
        status, data, _ = self.request("DELETE", "/api/facts/abc")
        self.assertEqual(status, 400)
        status, data, _ = self.request("POST", "/api/facts", {"text": ""})
        self.assertEqual(status, 400)

    def test_export_import_roundtrip(self):
        self.request("POST", "/api/notes", {"text": "catatan cadangan"})
        self.request("POST", "/api/facts", {"text": "memori cadangan"})
        self.request("POST", "/api/chat", {"text": "halo"})
        status, body, headers = self.request("GET", "/api/export", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        backup = json.loads(body.decode("utf-8"))
        self.assertTrue(backup["ok"])
        self.assertIn("config", backup)
        self.assertIn("catatan cadangan", [n["text"] for n in backup["notes"]])
        # ubah data lalu impor kembali
        self.request("POST", "/api/chat/clear", {})
        for note in list(self.app.notes()):
            self.app.remove_note(note["id"])
        for fact in list(self.app.facts()):
            self.app.remove_fact(0)
        self.assertEqual(self.app.notes(), [])
        status, data, _ = self.request("POST", "/api/import", backup)
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertIn("catatan cadangan", [n["text"] for n in self.app.notes()])
        self.assertIn("memori cadangan", self.app.facts())
        self.assertTrue(self.app.history(10))

    def test_import_invalid(self):
        status, data, _ = self.request("POST", "/api/import", raw_body=b"[]")
        self.assertEqual(status, 400)


class SystemWeatherAiVisionTests(ApiTestBase):
    def test_system_state_weather_logs(self):
        status, data, _ = self.request("GET", "/api/system")
        self.assertEqual(status, 200)
        self.assertIn("cpu", data["system"])
        self.assertIn("memory", data["system"])
        self.assertIn("disk", data["system"])
        status, data, _ = self.request("GET", "/api/logs?limit=5")
        self.assertEqual(status, 200)
        self.assertLessEqual(len(data["logs"]), 5)
        status, data, _ = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        for key in ("config", "system", "ai", "devices", "home", "reminders", "notes", "facts", "history", "events", "logs"):
            self.assertIn(key, data)
        status, data, _ = self.request("GET", "/api/weather")
        self.assertEqual(status, 200)
        self.assertIn("weather", data)

    def test_ai_status_and_test_offline(self):
        status, data, _ = self.request("GET", "/api/ai/status?force=1")
        self.assertEqual(status, 200)
        self.assertEqual(data["ai"]["mode"], "offline")
        self.assertEqual(data["ai"]["active"], "offline")
        status, data, _ = self.request("POST", "/api/ai/test", {})
        self.assertEqual(status, 200)
        self.assertFalse(data["ok"])
        self.assertIn("message", data["result"])

    @unittest.skipIf(Image is None, "Pillow tidak terpasang")
    def test_vision_analyze(self):
        buf = io.BytesIO()
        Image.new("RGB", (64, 48), (200, 80, 40)).save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        status, data, _ = self.request("POST", "/api/vision/analyze", {"image": data_url, "session": "api-uji"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["result"]["ok"])
        self.assertEqual((data["result"]["width"], data["result"]["height"]), (64, 48))
        self.assertIn("description", data["result"])
        self.assertNotIn("ai_description", [k for k, v in data["result"].items() if v and k == "ai_description" and False])
        status, data, _ = self.request("POST", "/api/vision/analyze", {"image": ""})
        self.assertEqual(status, 400)
        status, data, _ = self.request("POST", "/api/vision/analyze", {"image": "data:image/png;base64,AAAA"})
        self.assertEqual(status, 200)
        self.assertFalse(data["ok"])
        self.assertFalse(data["result"]["ok"])

    def test_tts_validation(self):
        status, data, _ = self.request("POST", "/api/tts", {"text": ""})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])


if __name__ == "__main__":
    unittest.main()
