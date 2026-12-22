"""Unit test untuk penyimpanan JSON atomik dan konfigurasi."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.config import DEFAULT_CONFIG, Config
from jarvis.store import JsonStore, atomic_write_json, read_json


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_atomic_write_and_read(self):
        target = self.dir / "sub" / "data.json"
        atomic_write_json(target, {"a": 1, "teks": "halo"})
        self.assertTrue(target.exists())
        self.assertEqual(json.loads(target.read_text("utf-8")), {"a": 1, "teks": "halo"})
        leftovers = list(target.parent.glob("*.tmp*"))
        self.assertEqual(leftovers, [])

    def test_read_json_corrupt_and_missing_returns_default_copy(self):
        default = {"x": [1]}
        self.assertEqual(read_json(self.dir / "nope.json", default), default)
        bad = self.dir / "bad.json"
        bad.write_text("{rusak", encoding="utf-8")
        result = read_json(bad, default)
        self.assertEqual(result, default)
        result["x"].append(2)
        self.assertEqual(default, {"x": [1]})

    def test_store_crud_and_type_guard(self):
        store = JsonStore(self.dir / "list.json", [])
        self.assertEqual(store.read(), [])
        store.write([1, 2])
        self.assertEqual(store.read(), [1, 2])
        # read mengembalikan salinan
        copy = store.read()
        copy.append(3)
        self.assertEqual(store.read(), [1, 2])
        # update mengembalikan nilai baru
        store.update(lambda items: items + [3])
        self.assertEqual(store.read(), [1, 2, 3])
        # update mutasi di tempat (mengembalikan None)
        def mutate(items):
            items.append(4)
        store.update(mutate)
        self.assertEqual(store.read(), [1, 2, 3, 4])
        with self.assertRaises(TypeError):
            store.write({"bukan": "list"})
        store.reset()
        self.assertEqual(store.read(), [])

    def test_store_recovers_corrupt_file(self):
        path = self.dir / "rusak.json"
        path.write_text("bukan json", encoding="utf-8")
        store = JsonStore(path, [])
        self.assertEqual(store.read(), [])
        store.write(["ok"])
        self.assertEqual(read_json(path, []), ["ok"])

    def test_concurrent_updates_are_not_lost(self):
        store = JsonStore(self.dir / "counter.json", [])

        def worker(n):
            for _ in range(25):
                store.update(lambda items: items + [n])

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(store.read()), 100)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_created_and_public_masks_secrets(self):
        cfg = Config(self.dir / "config.json")
        public = cfg.public()
        self.assertEqual(public["assistant_name"], "JARVIS")
        self.assertEqual(public["ai"]["openai_key"], "")
        self.assertFalse(public["ai"]["openai_key_set"])
        self.assertFalse(public["home"]["ha_token_set"])
        self.assertTrue((self.dir / "config.json").exists())

    def test_update_validation_and_secret_preservation(self):
        cfg = Config(self.dir / "config.json")
        cfg.update({"ai": {"openai_key": "rahasia-123", "mode": "ngawur", "temperature": 9}})
        public = cfg.public()
        self.assertTrue(public["ai"]["openai_key_set"])
        self.assertEqual(public["ai"]["openai_key"], "")
        self.assertEqual(cfg.get("ai.openai_key"), "rahasia-123")
        self.assertEqual(cfg.get("ai.mode"), "auto")
        self.assertEqual(cfg.get("ai.temperature"), 1.5)
        # Kunci kosong / bertopeng tidak menimpa rahasia.
        cfg.update({"ai": {"openai_key": "", "ollama_model": "qwen2.5"}})
        self.assertEqual(cfg.get("ai.openai_key"), "rahasia-123")
        cfg.update({"ai": {"openai_key": "********"}})
        self.assertEqual(cfg.get("ai.openai_key"), "rahasia-123")
        self.assertEqual(cfg.get("ai.ollama_model"), "qwen2.5")

    def test_unknown_fields_ignored_and_values_clamped(self):
        cfg = Config(self.dir / "config.json")
        cfg.update(
            {
                "tidak_ada": 1,
                "user_name": "  Budi  ",
                "unknown_section_key": "x",
                "voice": {"rate": 99, "pitch": 0.01, "volume": 5, "tak_dikenal": True},
                "vision": {"motion_sensitivity": 999, "analyze_interval_ms": 1},
                "home": {"sync_interval": 1, "ha_url": "http://ha.local/"},
                "weather": {"lat": 999, "lon": -999, "cache_minutes": 0},
            }
        )
        self.assertEqual(cfg.get("user_name"), "Budi")
        self.assertEqual(cfg.get("voice.rate"), 2.0)
        self.assertEqual(cfg.get("voice.pitch"), 0.3)
        self.assertEqual(cfg.get("voice.volume"), 1.0)
        self.assertNotIn("tak_dikenal", cfg.all()["voice"])
        self.assertEqual(cfg.get("vision.motion_sensitivity"), 80)
        self.assertEqual(cfg.get("vision.analyze_interval_ms"), 500)
        self.assertEqual(cfg.get("home.sync_interval"), 5)
        self.assertEqual(cfg.get("home.ha_url"), "http://ha.local")
        self.assertEqual(cfg.get("weather.lat"), 90)
        self.assertEqual(cfg.get("weather.lon"), -180)
        self.assertEqual(cfg.get("weather.cache_minutes"), 1)

    def test_reset_returns_defaults(self):
        cfg = Config(self.dir / "config.json")
        cfg.update({"user_name": "Budi", "ai": {"mode": "offline", "openai_key": "x"}})
        public = cfg.reset()
        self.assertEqual(public["user_name"], DEFAULT_CONFIG["user_name"])
        self.assertEqual(public["ai"]["mode"], "auto")
        self.assertEqual(cfg.get("ai.openai_key"), "")

    def test_persisted_between_instances(self):
        cfg = Config(self.dir / "config.json")
        cfg.update({"assistant_name": "FRIDAY", "weather": {"city": "Bandung"}})
        again = Config(self.dir / "config.json")
        self.assertEqual(again.get("assistant_name"), "FRIDAY")
        self.assertEqual(again.get("weather.city"), "Bandung")


if __name__ == "__main__":
    unittest.main()
