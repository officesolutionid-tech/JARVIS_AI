"""Unit test untuk otak JARVIS (router perintah lokal + fallback AI)."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.app import JarvisApp


class BrainTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = JarvisApp(self.tmp.name)
        # Paksa mode luring agar tidak ada panggilan jaringan.
        self.app.config.update({"ai": {"mode": "offline"}, "wake_word": "jarvis"})

    def tearDown(self):
        try:
            self.app.stop()
        except Exception:
            pass
        self.tmp.cleanup()

    def chat(self, text):
        return self.app.chat(text)


class GreetingAndSmallTalkTests(BrainTestCase):
    def test_empty_message(self):
        result = self.chat("   ")
        self.assertEqual(result["intent"], "empty")
        self.assertEqual(result["source"], "offline")

    def test_greeting_mentions_name_and_time(self):
        result = self.chat("halo")
        self.assertEqual(result["intent"], "greeting")
        self.assertIn("Selamat", result["reply"])
        self.assertIn("Tuan", result["reply"])
        self.assertIn("pukul", result["reply"])
        self.assertIn({"type": "ui", "tab": "hud"}, result["actions"])

    def test_greeting_with_command_in_one_sentence(self):
        result = self.chat("halo jarvis nyalakan kipas")
        self.assertEqual(result["intent"], "home_on")
        self.assertTrue(any("Kipas" in d["name"] and d["on"] for d in self.app.devices()))

    def test_thanks_goodbye_joke_affirmation(self):
        self.assertIn("Sama-sama", self.chat("terima kasih")["reply"])
        self.assertEqual(self.chat("sampai jumpa")["intent"], "goodbye")
        self.assertEqual(self.chat("ceritakan lelucon")["intent"], "joke")
        self.assertIn(self.chat("oke siap")["intent"], {"affirmation", "offline_fallback"})

    def test_identity_and_capabilities(self):
        ident = self.chat("kamu siapa")
        self.assertEqual(ident["intent"], "identity")
        self.assertIn("JARVIS", ident["reply"])
        caps = self.chat("apa yang bisa kamu lakukan")
        self.assertEqual(caps["intent"], "capabilities")
        self.assertIn("pengingat", caps["reply"].lower())

    def test_wake_word_only_and_with_command(self):
        result = self.chat("jarvis")
        self.assertEqual(result["intent"], "greeting")
        result = self.chat("jarvis jam berapa")
        self.assertEqual(result["intent"], "time")

    def test_unmatched_offline_mode_gives_helpful_fallback(self):
        result = self.chat("tuliskan puisi tentang awan")
        self.assertEqual(result["intent"], "offline_fallback")
        self.assertEqual(result["source"], "offline")
        self.assertIn("luring", result["reply"].lower())


class MathAndTimeTests(BrainTestCase):
    def test_arithmetic(self):
        cases = {
            "berapa 12 kali 8": "96",
            "berapa 12 * 8": "96",
            "hitung 100 dibagi 4": "25",
            "berapa 25% dari 200": "50",
            "berapa 2 pangkat 10": "1.024",
            "akar 144": "12",
            "berapa (3 + 4) * 2": "14",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                result = self.chat(text)
                self.assertEqual(result["intent"], "math", result)
                self.assertIn(expected, result["reply"])

    def test_division_by_zero_is_handled(self):
        result = self.chat("berapa 10 dibagi 0")
        self.assertEqual(result["intent"], "math_error")
        self.assertIn("belum bisa", result["reply"])

    def test_unsafe_or_unknown_tokens_do_not_execute(self):
        from jarvis.brain import _safe_eval

        result = self.chat("hitung __import__('os').system('echo pwn')")
        self.assertNotEqual(result.get("source"), "eval")
        self.assertIn(result["intent"], {"math_error", "offline_fallback", "system"})
        self.assertEqual(result["source"], "offline")
        with self.assertRaises(ValueError):
            _safe_eval(__import__("ast").parse("__import__('os').system('echo pwn')", mode="eval"))
        with self.assertRaises(ValueError):
            _safe_eval(__import__("ast").parse("2 ** 100000", mode="eval"))

    def test_time(self):
        result = self.chat("jam berapa sekarang")
        self.assertEqual(result["intent"], "time")
        self.assertRegex(result["reply"], r"\d{2}:\d{2}")
        self.assertIn("WIB", result["reply"])
        self.assertIn({"type": "clock"}, result["actions"])

    def test_decimal_format_indonesian(self):
        result = self.chat("berapa 1.5 + 2.25")
        self.assertEqual(result["intent"], "math")
        self.assertIn("3,75", result["reply"])


class MemoryAndNotesTests(BrainTestCase):
    def test_add_list_remove_note(self):
        added = self.chat("catat beli susu")
        self.assertEqual(added["intent"], "note_add")
        self.assertIn("beli susu", added["reply"])
        notes = self.app.notes()
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["text"], "beli susu")
        listed = self.chat("lihat catatan saya")
        self.assertEqual(listed["intent"], "note_list")
        self.assertIn("beli susu", listed["reply"])
        removed = self.chat("hapus catatan 1")
        self.assertEqual(removed["intent"], "note_remove")
        self.assertEqual(self.app.notes(), [])
        self.assertEqual(self.chat("lihat catatan")["intent"], "note_list")

    def test_remember_list_forget(self):
        added = self.chat("ingat bahwa saya suka kopi")
        self.assertEqual(added["intent"], "memory_add")
        self.assertIn("suka kopi", self.app.facts()[0])
        listed = self.chat("apa yang kamu ingat")
        self.assertEqual(listed["intent"], "memory_list")
        self.assertIn("kopi", listed["reply"])
        forgotten = self.chat("lupakan kopi")
        self.assertEqual(forgotten["intent"], "memory_remove")
        self.assertEqual(self.app.facts(), [])
        self.assertFalse(self.chat("lupakan kopi")["reply"].startswith("Sudah"))

    def test_set_user_name(self):
        result = self.chat("nama saya Budi")
        self.assertEqual(result["intent"], "memory_name")
        self.assertIn("Budi", result["reply"])
        self.assertEqual(self.app.config.get("user_name"), "Budi")
        self.assertIn("Budi", self.chat("siapa nama saya")["reply"])
        self.assertIn("Budi", self.chat("halo")["reply"])

    def test_facts_are_deduplicated(self):
        self.chat("ingat saya suka kopi")
        self.chat("ingat saya suka kopi")
        self.assertEqual(len(self.app.facts()), 1)


class ReminderTests(BrainTestCase):
    def test_relative_reminder_and_list_and_remove(self):
        result = self.chat("ingatkan saya 10 menit lagi minum")
        self.assertEqual(result["intent"], "reminder_add")
        self.assertIn("minum", result["reply"])
        reminders = self.app.reminders()
        self.assertEqual(len(reminders), 1)
        self.assertEqual(reminders[0]["text"], "minum")
        self.assertFalse(reminders[0]["fired"])
        self.assertIn({"type": "reminders"}, result["actions"])
        listed = self.chat("daftar pengingat")
        self.assertEqual(listed["intent"], "reminder_list")
        self.assertIn("minum", listed["reply"])
        removed = self.chat("hapus pengingat")
        self.assertEqual(removed["intent"], "reminder_remove")
        self.assertEqual(self.app.reminders(), [])
        self.assertEqual(self.chat("daftar pengingat")["intent"], "reminder_list")

    def test_absolute_reminder_and_repeat(self):
        result = self.chat("ingatkan saya jam 07:30 besok obat")
        self.assertEqual(result["intent"], "reminder_add")
        reminder = self.app.reminders()[0]
        self.assertIn("obat", reminder["text"])
        due = reminder["due"]
        self.assertTrue(due.endswith("T07:30:00") or "T07:30:00" in due)
        result = self.chat("ingatkan saya setiap hari jam 06:00 olahraga")
        self.assertEqual(result["intent"], "reminder_add")
        repeats = [r for r in self.app.reminders() if r["text"] == "olahraga"]
        self.assertEqual(repeats[0]["repeat"], "daily")

    def test_missing_time_gives_help(self):
        result = self.chat("ingatkan saya minum")
        self.assertEqual(result["intent"], "reminder_help")
        self.assertIn("Kapan", result["reply"])
        self.assertEqual(self.app.reminders(), [])

    def test_reminder_fires_via_scheduler(self):
        from datetime import datetime, timedelta, timezone

        self.app.add_reminder("cek", (datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat())
        # Pengingat dengan waktu lampau akan langsung berbunyi saat pengecekan.
        fired = self.app.scheduler.check_due(now=datetime.now(timezone.utc))
        self.assertEqual(len(fired), 1)
        events = self.app.scheduler.events(0)
        self.assertEqual(events[-1]["type"], "reminder")
        self.assertEqual(events[-1]["payload"]["reminder"]["text"], "cek")


class SmartHomeTests(BrainTestCase):
    def test_default_devices_seeded(self):
        devices = self.app.devices()
        self.assertGreaterEqual(len(devices), 7)
        self.assertTrue(all(not d["on"] for d in devices))

    def test_on_off_specific_and_all(self):
        result = self.chat("nyalakan lampu ruang tamu")
        self.assertEqual(result["intent"], "home_on")
        self.assertIn("Lampu Ruang Tamu", result["reply"])
        self.assertIn("80%", result["reply"])
        state = {d["id"]: d["on"] for d in self.app.devices()}
        self.assertTrue(state["lampu-ruang-tamu"])
        self.assertFalse(state["lampu-kamar"])
        result = self.chat("nyalakan lampu")
        self.assertEqual(result["intent"], "home_on")
        lights = [d for d in self.app.devices() if d["type"] == "light"]
        self.assertTrue(all(d["on"] for d in lights))
        result = self.chat("matikan semua")
        self.assertEqual(result["intent"], "home_off")
        self.assertTrue(all(not d["on"] for d in self.app.devices()))

    def test_set_level_and_ac_temperature(self):
        result = self.chat("atur lampu tamu 50")
        self.assertEqual(result["intent"], "home_set")
        self.assertIn("50%", result["reply"])
        device = next(d for d in self.app.devices() if d["id"] == "lampu-ruang-tamu")
        self.assertTrue(device["on"])
        self.assertEqual(device["level"], 50)
        result = self.chat("atur ac kamar 22")
        self.assertEqual(result["intent"], "home_set")
        ac = next(d for d in self.app.devices() if d["type"] == "ac")
        self.assertEqual(ac["temperature"], 22)

    def test_unknown_device(self):
        result = self.chat("nyalakan pesawat luar angkasa")
        self.assertEqual(result["intent"], "home_not_found")
        self.assertIn("tidak menemukan", result["reply"].lower())

    def test_status_rumah(self):
        result = self.chat("status rumah")
        self.assertEqual(result["intent"], "home_status")
        self.assertIn("perangkat terdaftar", result["reply"])


class SystemAndWeatherTests(BrainTestCase):
    def test_status_sistem(self):
        result = self.chat("status sistem")
        self.assertEqual(result["intent"], "system")
        self.assertIn("CPU", result["reply"])
        self.assertIn("RAM", result["reply"])
        self.assertIn({"type": "system"}, result["actions"])

    def test_cuaca_uses_service_data(self):
        self.app.weather._fetch = lambda lat, lon, timeout=7.0: {
            "ok": True,
            "city": "Jakarta",
            "lat": lat,
            "lon": lon,
            "temperature": 30.5,
            "feels_like": 33.0,
            "humidity": 70,
            "wind": 5.0,
            "description": "Cerah",
            "icon": "☀️",
            "max": 32,
            "min": 25,
            "rain_chance": 10,
            "updated": "2026-01-01T00:00:00+00:00",
            "source": "uji",
            "stale": False,
        }
        self.app.weather._last_attempt = 0
        result = self.chat("bagaimana cuaca jakarta")
        self.assertEqual(result["intent"], "weather")
        self.assertIn("Cerah", result["reply"])
        self.assertIn("30.5°C", result["reply"])
        self.assertIn({"type": "weather"}, result["actions"])
        self.assertEqual(result["data"]["city"], "Jakarta")

    def test_cuaca_failure_is_graceful(self):
        from jarvis.weather import WeatherService
        from unittest.mock import patch

        service = WeatherService(self.app.config, self.app.data_dir)
        with patch.object(service, "_fetch", side_effect=OSError("tanpa internet")):
            data = service.current(force=True)
        self.assertFalse(data["ok"])
        self.assertIn("Tidak ada koneksi", data["error"])
        self.assertIn("Tidak ada koneksi", service.summary(data))


class VisionIntentTests(BrainTestCase):
    def test_camera_intents(self):
        cases = {
            "nyalakan kamera": "vision_start",
            "matikan kamera": "vision_stop",
            "ambil foto": "vision_snapshot",
            "lihat sekitar": "vision_analyze",
        }
        for text, intent in cases.items():
            with self.subTest(text=text):
                result = self.chat(text)
                self.assertEqual(result["intent"], intent)
                self.assertEqual(result["actions"][0]["type"], "camera")
        # "buka kamera" berarti menyalakan kamera; panel dibuka oleh kata "kamera" saja.
        opened = self.chat("kamera")
        self.assertEqual(opened["intent"], "vision_open")
        self.assertEqual(opened["actions"][0], {"type": "ui", "tab": "vision"})

    def test_start_has_start_action(self):
        result = self.chat("aktifkan kamera")
        self.assertEqual(result["intent"], "vision_start")
        self.assertEqual(result["actions"][0], {"type": "camera", "action": "start"})
        stop = self.chat("tutup kamera")
        self.assertEqual(stop["actions"][0], {"type": "camera", "action": "stop"})


class HistoryAndFallbackTests(BrainTestCase):
    def test_history_recorded(self):
        self.chat("halo")
        history = self.app.history(10)
        roles = [h["role"] for h in history]
        self.assertEqual(roles[-2:], ["user", "assistant"])
        self.assertEqual(history[-2]["text"], "halo")
        self.assertEqual(history[-1]["intent"], "greeting")
        self.app.clear_history()
        self.assertEqual(self.app.history(10), [])

    def test_ai_fallback_uses_engine_when_active(self):
        # Simulasikan engine AI aktif dengan stub chat.
        self.app.ai.chat = lambda messages, system_prompt=None: {
            "ok": True,
            "text": "Jawaban dari model uji.",
            "provider": "ollama",
            "model": "qwen-uji",
        }
        original_status = self.app.ai.status
        self.app.ai.status = lambda force=False, probe=True: {
            "mode": "auto",
            "active": "ollama",
            "ollama": {"available": True, "url": "http://127.0.0.1:11434", "models": ["qwen-uji"], "model": "qwen-uji", "error": None},
            "openai": {"configured": False, "base": "", "model": ""},
            "vision": {"available": False, "model": None},
        }
        try:
            result = self.chat("tuliskan puisi singkat tentang awan")
        finally:
            self.app.ai.status = original_status
        self.assertEqual(result["intent"], "ai_chat")
        self.assertEqual(result["source"], "ollama")
        self.assertEqual(result["reply"], "Jawaban dari model uji.")

    def test_ai_error_switches_to_offline_message(self):
        self.app.ai.chat = lambda messages, system_prompt=None: {
            "ok": False,
            "text": "",
            "provider": "ollama",
            "model": "qwen-uji",
            "error": "koneksi ditolak",
        }
        original_status = self.app.ai.status
        self.app.ai.status = lambda force=False, probe=True: {
            "mode": "auto",
            "active": "ollama",
            "ollama": {"available": True, "url": "http://127.0.0.1:11434", "models": ["qwen-uji"], "model": "qwen-uji", "error": None},
            "openai": {"configured": False, "base": "", "model": ""},
            "vision": {"available": False, "model": None},
        }
        try:
            result = self.chat("tuliskan puisi tentang awan")
        finally:
            self.app.ai.status = original_status
        self.assertEqual(result["intent"], "ai_error")
        self.assertIn("koneksi ditolak", result["reply"])
        self.assertEqual(result["source"], "offline")


if __name__ == "__main__":
    unittest.main()
