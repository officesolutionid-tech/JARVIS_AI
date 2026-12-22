"""Unit test untuk layanan rumah pintar demo dan integrasi Home Assistant."""

from __future__ import annotations

import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.config import Config
from jarvis.smarthome import DEMO_DEVICES, SmartHome
from jarvis.store import JsonStore


class SmartHomeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.config = Config(self.dir / "config.json")
        self.store = JsonStore(self.dir / "devices.json", [])
        self.home = SmartHome(self.config, self.store)

    def tearDown(self):
        self.tmp.cleanup()


class DemoDeviceTests(SmartHomeBase):
    def test_seed_creates_demo_devices_once(self):
        devices = self.home.devices()
        self.assertEqual(len(devices), len(DEMO_DEVICES))
        self.assertEqual(self.home.source(), "demo")
        # seed ulang tidak menggandakan
        SmartHome(self.config, self.store)
        self.assertEqual(len(self.home.devices()), len(DEMO_DEVICES))

    def test_resolve_by_name_alias_room_type(self):
        self.assertEqual(self.home.resolve("lampu ruang tamu")[0]["id"], "lampu-ruang-tamu")
        self.assertEqual(self.home.resolve("lampu tamu")[0]["id"], "lampu-ruang-tamu")
        self.assertEqual(self.home.resolve("kipas")[0]["id"], "kipas-angin")
        self.assertEqual(self.home.resolve("ac kamar")[0]["id"], "ac-kamar")
        self.assertEqual(self.home.resolve("tidak-ada-yang-cocok"), [])

    def test_resolve_plural_and_all(self):
        lights = self.home.resolve("lampu")
        self.assertEqual({d["id"] for d in lights}, {"lampu-ruang-tamu", "lampu-kamar", "lampu-dapur"})
        all_devices = self.home.resolve("semua")
        self.assertEqual(len(all_devices), len(DEMO_DEVICES))
        self.assertEqual(len(self.home.resolve("semua lampu")), 3)

    def test_toggle_and_set_device(self):
        toggled = self.home.toggle("lampu-kamar")
        self.assertTrue(toggled["on"])
        toggled = self.home.toggle("lampu-kamar")
        self.assertFalse(toggled["on"])
        self.assertIsNone(self.home.toggle("tidak-ada"))

        device = self.home.resolve("lampu tamu")[0]
        updated = self.home.set_device(device, level=45)
        self.assertTrue(updated["on"])
        self.assertEqual(updated["level"], 45)
        # level di luar batas dijepit
        updated = self.home.set_device(updated, level=500)
        self.assertEqual(updated["level"], 100)
        updated = self.home.set_device(updated, on=False)
        self.assertFalse(updated["on"])

        ac = self.home.resolve("ac kamar")[0]
        updated = self.home.set_device(ac, temperature=40)
        self.assertEqual(updated["temperature"], 30.0)
        updated = self.home.set_many([updated], temperature=16)[0]
        self.assertEqual(updated["temperature"], 16.0)

    def test_set_many_reports_per_device(self):
        devices = self.home.resolve("lampu")
        results = self.home.set_many(devices, on=True)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["on"] for item in results))

    def test_add_and_remove_device(self):
        added = self.home.add_device("Kipas Kamar", "fan", "Kamar", aliases=["kipas tidur"])
        self.assertEqual(added["id"], "kipas-kamar")
        self.assertEqual(added["type"], "fan")
        self.assertFalse(added["on"])
        self.assertEqual(added["level"], 80)
        duplicate = self.home.add_device("Kipas Kamar", "fan", "Kamar")
        self.assertEqual(duplicate["id"], "kipas-kamar-2")
        self.assertEqual(self.home.resolve("kipas tidur")[0]["id"], "kipas-kamar")
        weird = self.home.add_device("Saklar X", "tipe-aneh", "", None)
        self.assertEqual(weird["type"], "switch")
        with self.assertRaises(ValueError):
            self.home.add_device("   ", "light")
        self.assertTrue(self.home.remove_device(added["id"]))
        self.assertFalse(self.home.remove_device(added["id"]))

    def test_describe_and_summary(self):
        device = self.home.resolve("lampu tamu")[0]
        self.assertEqual(self.home.describe_device(device), "Lampu Ruang Tamu mati.")
        self.home.set_device(device, on=True, level=70)
        device = self.home.resolve("lampu tamu")[0]
        self.assertEqual(self.home.describe_device(device), "Lampu Ruang Tamu menyala pada 70%.")
        summary = self.home.summary()
        self.assertIn("7 perangkat terdaftar", summary)
        self.assertIn("1 menyala", summary)

    def test_sync_without_ha_is_noop_demo(self):
        result = self.home.sync(force=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["source"], "demo")


class HomeAssistantTests(SmartHomeBase):
    def setUp(self):
        super().setUp()
        self.config.update({"home": {"ha_url": "http://ha.local:8123/", "ha_token": "token-uji"}})

    def test_configured_source(self):
        self.assertTrue(self.home.ha_configured())
        self.assertEqual(self.home.source(), "home_assistant")

    def test_sync_parses_states_and_uses_cache(self):
        states = [
            {
                "entity_id": "light.ruang_tamu",
                "state": "on",
                "attributes": {"friendly_name": "Lampu Ruang Tamu", "brightness": 128, "area_id": "Ruang Tamu"},
            },
            {
                "entity_id": "switch.colokan_meja",
                "state": "off",
                "attributes": {"friendly_name": "Colokan Meja"},
            },
            {
                "entity_id": "fan.kipas_kamar",
                "state": "on",
                "attributes": {"percentage": 60},
            },
            {
                "entity_id": "climate.ac_kamar",
                "state": "cool",
                "attributes": {"temperature": 23.5, "current_temperature": 26.0},
            },
            {"entity_id": "sensor.suhu", "state": "30", "attributes": {}},
            {"entity_id": "light.rusak", "state": "unavailable", "attributes": {}},
        ]
        with patch.object(self.home, "_ha_request", return_value=states) as mocked:
            result = self.home.sync(force=True)
            self.assertTrue(result["ok"])
            self.assertEqual(result["count"], 5)
            devices = self.home.devices()
            by_id = {d["id"]: d for d in devices}
            self.assertTrue(by_id["light.ruang_tamu"]["on"])
            self.assertEqual(by_id["light.ruang_tamu"]["level"], 50)
            self.assertEqual(by_id["light.ruang_tamu"]["room"], "Ruang Tamu")
            self.assertEqual(by_id["light.ruang_tamu"]["type"], "light")
            self.assertEqual(by_id["light.ruang_tamu"]["source"], "home_assistant")
            self.assertEqual(by_id["switch.colokan_meja"]["type"], "plug")
            self.assertFalse(by_id["switch.colokan_meja"]["on"])
            self.assertEqual(by_id["fan.kipas_kamar"]["level"], 60)
            self.assertEqual(by_id["climate.ac_kamar"]["type"], "ac")
            self.assertEqual(by_id["climate.ac_kamar"]["temperature"], 23.5)
            self.assertTrue(by_id["climate.ac_kamar"]["on"])
            self.assertFalse(by_id["light.rusak"]["available"])
            self.assertEqual(self.home.devices()[0]["id"], "light.ruang_tamu")
            self.assertEqual(mocked.call_count, 1)
            # Panggilan kedua dalam interval memakai cache.
            self.home.devices(force=False)
            self.assertEqual(mocked.call_count, 1)
            self.home.devices(force=True)
            self.assertEqual(mocked.call_count, 2)

    def test_sync_failure_keeps_last_error_and_falls_back(self):
        with patch.object(self.home, "_ha_request", side_effect=RuntimeError("HA mati")):
            result = self.home.sync(force=True)
        self.assertFalse(result["ok"])
        self.assertIn("HA mati", result["error"])
        self.assertEqual(self.home.last_error, "HA mati")
        # Tanpa cache, demo lokal tetap ditampilkan.
        devices = self.home.devices()
        self.assertEqual(len(devices), len(DEMO_DEVICES))
        self.assertEqual(devices[0]["source"], "demo")

    def test_control_ha_light_and_climate(self):
        states = [
            {"entity_id": "light.ruang_tamu", "state": "off", "attributes": {"friendly_name": "Lampu Ruang Tamu"}},
            {"entity_id": "climate.ac_kamar", "state": "off", "attributes": {"temperature": 24}},
        ]
        calls = []

        def fake_request(path, method="GET", payload=None):
            calls.append((path, method, payload))
            if path == "/api/states":
                return states
            return {}

        with patch.object(self.home, "_ha_request", side_effect=fake_request):
            self.home.sync(force=True)
            device = self.home.devices()[0]
            updated = self.home.set_device(device, on=True, level=40)
            self.assertTrue(updated["on"])
            self.assertEqual(updated["level"], 40)
            calls.clear()
            updated = self.home.set_device(updated, on=False)
            self.assertFalse(updated["on"])
            updated = self.home.set_device(updated, level=70)
            self.assertTrue(updated["on"])
            self.assertEqual(updated["level"], 70)
            ac = next(d for d in self.home.devices() if d["entity_id"] == "climate.ac_kamar")
            updated_ac = self.home.set_device(ac, on=True, temperature=21)
            self.assertEqual(updated_ac["temperature"], 21)
            paths = [c[0] for c in calls]
            self.assertIn("/api/services/light/turn_on", paths)
            self.assertIn("/api/services/climate/set_temperature", paths)
            self.assertTrue(all(c[1] == "POST" for c in calls))
            payload = next(c[2] for c in calls if c[0] == "/api/services/climate/set_temperature")
            self.assertEqual(payload["temperature"], 21)

    def test_ha_control_error_propagates_to_set_many(self):
        states = [{"entity_id": "light.ruang_tamu", "state": "off", "attributes": {"friendly_name": "Lampu"}}]
        with patch.object(self.home, "_ha_request", return_value=states):
            self.home.sync(force=True)
        with patch.object(self.home, "_ha_request", side_effect=RuntimeError("gagal kendali")):
            device = self.home.devices()[0]
            results = self.home.set_many([device], on=True)
        self.assertEqual(results[0]["error"], "gagal kendali")
        self.assertEqual(self.home.last_error, "gagal kendali")


if __name__ == "__main__":
    unittest.main()
