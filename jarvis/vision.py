"""Analisis bingkai kamera: kecerahan, warna, ketajaman, dan gerakan."""

from __future__ import annotations

import base64
import io
import math
import threading
import time
from typing import Any

try:  # Pillow sangat membantu, tetapi aplikasi tetap jalan tanpanya.
    from PIL import Image, ImageChops, ImageFilter, ImageStat
except Exception:  # pragma: no cover - hanya bila Pillow tidak terpasang
    Image = None  # type: ignore[assignment]
    ImageChops = None  # type: ignore[assignment]
    ImageFilter = None  # type: ignore[assignment]
    ImageStat = None  # type: ignore[assignment]

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_SESSIONS = 8
SESSION_TTL = 120.0


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _decode_data_url(data: str) -> bytes:
    if not isinstance(data, str) or not data:
        raise ValueError("Gambar kosong")
    raw = data.strip()
    if raw.startswith("data:"):
        _, _, raw = raw.partition(",")
    try:
        blob = base64.b64decode(raw, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Data gambar bukan base64 yang valid") from exc
    if not blob:
        raise ValueError("Gambar kosong")
    if len(blob) > MAX_IMAGE_BYTES:
        raise ValueError("Gambar terlalu besar (maksimal 8 MB)")
    return blob


def _scene_words(brightness: float, contrast: float, warmth: float) -> list[str]:
    words: list[str] = []
    if brightness < 35:
        words.append("gelap")
    elif brightness < 80:
        words.append("remang-remang")
    elif brightness > 210:
        words.append("sangat terang")
    else:
        words.append("cukup terang")
    if contrast < 18:
        words.append("kontras rendah")
    elif contrast > 70:
        words.append("kontras tinggi")
    if warmth > 18:
        words.append("warna hangat")
    elif warmth < -18:
        words.append("warna dingin")
    return words


class VisionAnalyzer:
    """Stateless per request, dengan cache kecil untuk mendeteksi gerakan."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._frames: dict[str, tuple[Any, float]] = {}

    def _remember(self, session: str, thumb) -> None:
        now = time.time()
        with self._lock:
            self._frames[session] = (thumb, now)
            if len(self._frames) > MAX_SESSIONS:
                oldest = sorted(self._frames.items(), key=lambda item: item[1][1])
                for key, _ in oldest[: len(self._frames) - MAX_SESSIONS]:
                    self._frames.pop(key, None)
            for key, (_, stamp) in list(self._frames.items()):
                if now - stamp > SESSION_TTL:
                    self._frames.pop(key, None)

    def _motion(self, session: str, gray, sensitivity: int) -> dict[str, Any] | None:
        if not session:
            return None
        thumb = gray.resize((160, 120))
        now = time.time()
        with self._lock:
            previous = self._frames.get(session)
        self._remember(session, thumb)
        if not previous or now - previous[1] > SESSION_TTL:
            return {"score": 0.0, "box": None, "available": False}
        try:
            diff = ImageChops.difference(previous[0], thumb)
            threshold = max(5, min(80, int(sensitivity)))
            mask = diff.point(lambda value: 255 if value >= threshold else 0)
            histogram = mask.histogram()
            changed = histogram[255] if len(histogram) > 255 else 0
            total = 160 * 120
            box = mask.getbbox()
            score = round(changed / total * 100, 2)
            box_out = None
            if box:
                # Kembalikan dalam koordinat 0..1 agar mudah digambar di UI.
                box_out = {
                    "x": round(box[0] / 160, 3),
                    "y": round(box[1] / 120, 3),
                    "w": round((box[2] - box[0]) / 160, 3),
                    "h": round((box[3] - box[1]) / 120, 3),
                }
            return {"score": score, "box": box_out, "available": True}
        except Exception:
            return {"score": 0.0, "box": None, "available": False}

    def analyze(
        self,
        data: str,
        session: str = "",
        sensitivity: int = 28,
        ai=None,
        describe: bool = False,
        prompt: str = "",
    ) -> dict[str, Any]:
        if Image is None:
            return {
                "ok": False,
                "error": "Pillow belum terpasang. Jalankan: pip install Pillow",
            }
        try:
            blob = _decode_data_url(data)
            image = Image.open(io.BytesIO(blob))
            image.load()
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"Gambar tidak dapat dibaca: {exc}"}

        original_width, original_height = image.size
        image = image.convert("RGB")
        image.thumbnail((480, 480))

        gray = image.convert("L")
        stats = ImageStat.Stat(gray)
        brightness = float(stats.mean[0])
        contrast = float(stats.stddev[0])

        edges = gray.filter(ImageFilter.FIND_EDGES)
        sharpness = float(ImageStat.Stat(edges).mean[0])

        rgb_stats = ImageStat.Stat(image)
        red, green, blue = rgb_stats.mean[:3]
        warmth = float(red - blue)

        colors: list[dict[str, Any]] = []
        try:
            small = image.resize((96, 96))
            quantized = small.quantize(colors=5, method=Image.MEDIANCUT)
            palette = quantized.getpalette() or []
            counts = sorted(quantized.getcolors() or [], reverse=True)
            total_pixels = sum(count for count, _ in counts) or 1
            for count, index in counts[:5]:
                base = index * 3
                if base + 2 >= len(palette):
                    continue
                r, g, b = palette[base : base + 3]
                colors.append(
                    {
                        "hex": f"#{r:02x}{g:02x}{b:02x}",
                        "ratio": round(count / total_pixels * 100, 1),
                    }
                )
        except Exception:
            colors = []

        motion = self._motion(session, gray, sensitivity)
        words = _scene_words(brightness, contrast, warmth)
        description = (
            f"Gambar {original_width}×{original_height}. Adegan {', '.join(words)}. "
            f"Kecerahan {brightness:.0f}/255, kontras {contrast:.0f}, "
            f"ketajaman {sharpness:.1f}."
        )
        if motion and motion.get("available"):
            if motion["score"] >= 1.0:
                description += f" Gerakan terdeteksi sekitar {motion['score']}% bidang pandang."
            else:
                description += " Tidak ada gerakan berarti dibandingkan bingkai sebelumnya."

        result: dict[str, Any] = {
            "ok": True,
            "width": original_width,
            "height": original_height,
            "brightness": round(brightness, 1),
            "contrast": round(contrast, 1),
            "sharpness": round(sharpness, 2),
            "warmth": round(warmth, 1),
            "colors": colors,
            "motion": motion,
            "scene": words,
            "description": description,
            "objects": [],
            "ai_description": None,
            "analyzed_at": time.time(),
        }

        if describe and ai is not None:
            question = prompt or (
                "Jelaskan isi gambar ini secara singkat dalam bahasa Indonesia. "
                "Sebutkan objek utama, situasi, dan hal menarik yang terlihat. "
                "Jangan mengarang detail yang tidak terlihat."
            )
            ai_result = ai.describe_image(base64.b64encode(blob).decode("ascii"), question)
            if ai_result.get("ok"):
                result["ai_description"] = ai_result.get("text")
                result["ai_model"] = ai_result.get("model")
            else:
                result["ai_error"] = ai_result.get("error", "Model visual tidak tersedia.")
        return result

    @staticmethod
    def format_summary(result: dict[str, Any]) -> str:
        if not result.get("ok"):
            return result.get("error", "Analisis gambar gagal.")
        text = result.get("ai_description") or result.get("description", "")
        colors = result.get("colors") or []
        if colors:
            text += " Warna dominan: " + ", ".join(
                f"{item['hex']} ({item['ratio']}%)" for item in colors[:3]
            ) + "."
        return text
