"""Unit test untuk analisis gambar lokal (Pillow) dan fallback aman."""

from __future__ import annotations

import base64
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.vision import VisionAnalyzer, _decode_data_url, _scene_words
import jarvis.vision as vision_module

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


def make_png(width=120, height=80, color=(180, 90, 50)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


class DecodeTests(unittest.TestCase):
    def test_decode_plain_and_data_url(self):
        blob = b"abc123"
        encoded = base64.b64encode(blob).decode()
        self.assertEqual(_decode_data_url(encoded), blob)
        self.assertEqual(_decode_data_url("data:image/png;base64," + encoded), blob)

    def test_decode_rejects_empty_and_oversized(self):
        with self.assertRaises(ValueError):
            _decode_data_url("")
        with self.assertRaises(ValueError):
            _decode_data_url("data:image/png;base64," + base64.b64encode(b"x" * (8 * 1024 * 1024 + 1)).decode())

    def test_scene_words(self):
        self.assertIn("gelap", _scene_words(10, 10, 0))
        self.assertIn("sangat terang", _scene_words(240, 10, 0))
        self.assertIn("kontras tinggi", _scene_words(128, 90, 0))
        self.assertIn("warna hangat", _scene_words(128, 40, 40))
        self.assertIn("warna dingin", _scene_words(128, 40, -40))


@unittest.skipIf(Image is None, "Pillow tidak terpasang")
class VisionAnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = VisionAnalyzer()

    def test_analyze_solid_image(self):
        result = self.analyzer.analyze(make_png(color=(200, 80, 40)))
        self.assertTrue(result["ok"])
        self.assertEqual((result["width"], result["height"]), (120, 80))
        self.assertGreater(result["brightness"], 80)
        self.assertEqual(result["contrast"], 0.0)
        self.assertIn("kontras rendah", result["description"])
        self.assertIn("warna hangat", result["description"])
        self.assertGreater(result["sharpness"], 0)
        self.assertTrue(result["colors"])
        self.assertTrue(all(c["hex"].startswith("#") for c in result["colors"]))
        self.assertIsNone(result["motion"])
        self.assertIsNone(result["ai_description"])
        self.assertNotIn("error", result)

    def test_invalid_image_returns_error(self):
        result = self.analyzer.analyze("data:image/png;base64," + base64.b64encode(b"bukan gambar").decode())
        self.assertFalse(result["ok"])
        self.assertIn("tidak dapat dibaca", result["error"])

    def test_motion_first_frame_then_detected(self):
        dark = make_png(color=(20, 20, 20))
        first = self.analyzer.analyze(dark, session="uji", sensitivity=20)
        # Bingkai pertama belum punya pembanding.
        self.assertFalse(first["motion"]["available"])
        self.assertEqual(first["motion"]["score"], 0.0)
        bright = make_png(color=(220, 220, 220))
        second = self.analyzer.analyze(bright, session="uji", sensitivity=20)
        self.assertTrue(second["motion"]["available"])
        self.assertGreater(second["motion"]["score"], 90)
        self.assertIsNotNone(second["motion"]["box"])
        self.assertIn("Gerakan terdeteksi", second["description"])
        third = self.analyzer.analyze(bright, session="uji", sensitivity=20)
        self.assertEqual(third["motion"]["score"], 0.0)
        self.assertIn("Tidak ada gerakan", third["description"])

    def test_session_cache_is_bounded(self):
        img = make_png(width=16, height=16)
        for i in range(12):
            self.analyzer.analyze(img, session=f"s{i}")
        self.assertLessEqual(len(self.analyzer._frames), 8)

    def test_describe_with_fake_ai_success_and_failure(self):
        class FakeAI:
            def __init__(self, ok=True):
                self.ok = ok
                self.calls = []

            def describe_image(self, base64_image, prompt):
                self.calls.append((base64_image, prompt))
                if self.ok:
                    return {"ok": True, "text": "Sebuah bidang oranye.", "model": "model-visual", "error": None}
                return {"ok": False, "text": "", "error": "model visual tidak menjawab"}

        ai = FakeAI()
        result = self.analyzer.analyze(make_png(), ai=ai, describe=True)
        self.assertEqual(result["ai_description"], "Sebuah bidang oranye.")
        self.assertEqual(result["ai_model"], "model-visual")
        self.assertEqual(len(ai.calls), 1)
        self.assertTrue(ai.calls[0][0])
        self.assertIn("Jelaskan isi gambar", ai.calls[0][1])

        bad = FakeAI(ok=False)
        result = self.analyzer.analyze(make_png(), ai=bad, describe=True, prompt="Apa ini?")
        self.assertIsNone(result["ai_description"])
        self.assertEqual(result["ai_error"], "model visual tidak menjawab")

    def test_describe_not_called_without_flag(self):
        class ExplodingAI:
            def describe_image(self, *args, **kwargs):
                raise AssertionError("tidak boleh dipanggil")

        result = self.analyzer.analyze(make_png(), ai=ExplodingAI(), describe=False)
        self.assertTrue(result["ok"])

    def test_format_summary(self):
        result = self.analyzer.analyze(make_png(color=(200, 80, 40)))
        summary = VisionAnalyzer.format_summary(result)
        self.assertIn("Warna dominan", summary)
        self.assertEqual(VisionAnalyzer.format_summary({"ok": False, "error": "rusak"}), "rusak")


class WithoutPillowTests(unittest.TestCase):
    def test_analyze_without_pillow_returns_clear_error(self):
        import unittest.mock as mock

        analyzer = VisionAnalyzer()
        with mock.patch.object(vision_module, "Image", None):
            result = analyzer.analyze("data:image/png;base64,AAAA")
        self.assertFalse(result["ok"])
        self.assertIn("Pillow", result["error"])


if __name__ == "__main__":
    unittest.main()
