"""Cuaca lokal lewat Open-Meteo, dengan cache dan mode luring."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .store import atomic_write_json, read_json

WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Cerah", "☀️"),
    1: ("Cerah berawan", "🌤️"),
    2: ("Berawan sebagian", "⛅"),
    3: ("Berawan", "☁️"),
    45: ("Berkabut", "🌫️"),
    48: ("Kabut beku", "🌫️"),
    51: ("Gerimis ringan", "🌦️"),
    53: ("Gerimis", "🌦️"),
    55: ("Gerimis lebat", "🌧️"),
    56: ("Gerimis beku", "🌧️"),
    57: ("Gerimis beku lebat", "🌧️"),
    61: ("Hujan ringan", "🌦️"),
    63: ("Hujan", "🌧️"),
    65: ("Hujan lebat", "🌧️"),
    66: ("Hujan beku", "🌧️"),
    67: ("Hujan beku lebat", "🌧️"),
    71: ("Salju ringan", "🌨️"),
    73: ("Salju", "🌨️"),
    75: ("Salju lebat", "❄️"),
    77: ("Butiran salju", "🌨️"),
    80: ("Hujan lokal", "🌦️"),
    81: ("Hujan lokal lebat", "🌧️"),
    82: ("Hujan sangat lebat", "⛈️"),
    85: ("Hujan salju", "🌨️"),
    86: ("Hujan salju lebat", "❄️"),
    95: ("Badai petir", "⛈️"),
    96: ("Badai petir + es", "⛈️"),
    99: ("Badai petir hebat + es", "⛈️"),
}


def describe_code(code: Any) -> tuple[str, str]:
    try:
        number = int(code)
    except (TypeError, ValueError):
        return "Tidak diketahui", "🌡️"
    return WMO_CODES.get(number, ("Cuaca kode " + str(number), "🌡️"))


class WeatherService:
    """Ambil cuaca saat ini; jangan pernah membuat UI gagal saat offline."""

    def __init__(self, config, data_dir: Path):
        self.config = config
        self.cache_path = Path(data_dir) / "weather.json"
        self._lock = threading.RLock()
        self._cache: dict[str, Any] | None = read_json(self.cache_path, None)
        if not isinstance(self._cache, dict):
            self._cache = None
        self._last_attempt = 0.0

    def cached(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._cache) if self._cache else None

    def _fetch(self, lat: float, lon: float, timeout: float = 7.0) -> dict[str, Any]:
        params = urllib.parse.urlencode(
            {
                "latitude": f"{lat:.4f}",
                "longitude": f"{lon:.4f}",
                "current": ",".join(
                    [
                        "temperature_2m",
                        "relative_humidity_2m",
                        "apparent_temperature",
                        "is_day",
                        "precipitation",
                        "weather_code",
                        "cloud_cover",
                        "wind_speed_10m",
                    ]
                ),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": "2",
            }
        )
        url = "https://api.open-meteo.com/v1/forecast?" + params
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "JARVIS-AI/1.0 (+lokal)"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        current = payload.get("current") or {}
        daily = payload.get("daily") or {}
        code = current.get("weather_code")
        desc, icon = describe_code(code)
        daily_max = (daily.get("temperature_2m_max") or [None])[0]
        daily_min = (daily.get("temperature_2m_min") or [None])[0]
        rain = (daily.get("precipitation_probability_max") or [None])[0]
        return {
            "ok": True,
            "city": self.config.get("weather.city", "Jakarta"),
            "lat": lat,
            "lon": lon,
            "temperature": current.get("temperature_2m"),
            "feels_like": current.get("apparent_temperature"),
            "humidity": current.get("relative_humidity_2m"),
            "precipitation": current.get("precipitation"),
            "cloud_cover": current.get("cloud_cover"),
            "wind": current.get("wind_speed_10m"),
            "is_day": bool(current.get("is_day", 1)),
            "code": code,
            "description": desc,
            "icon": icon,
            "max": daily_max,
            "min": daily_min,
            "rain_chance": rain,
            "updated": datetime.now(timezone.utc).isoformat(),
            "source": "Open-Meteo",
            "stale": False,
        }

    def current(self, force: bool = False) -> dict[str, Any]:
        city = self.config.get("weather.city", "Jakarta")
        lat = float(self.config.get("weather.lat", -6.2088))
        lon = float(self.config.get("weather.lon", 106.8456))
        cache_minutes = int(self.config.get("weather.cache_minutes", 10))
        now = time.time()
        with self._lock:
            cache = dict(self._cache) if self._cache else None
            last_attempt = self._last_attempt

        if cache and not force:
            try:
                updated = datetime.fromisoformat(cache.get("updated", ""))
                age_minutes = (datetime.now(timezone.utc) - updated).total_seconds() / 60
            except (ValueError, TypeError):
                age_minutes = cache_minutes + 1
            if age_minutes < cache_minutes:
                cache["cached"] = True
                cache["city"] = city
                return cache

        if not force and now - last_attempt < 20:
            if cache:
                cache["cached"] = True
                cache["stale"] = True
                cache["city"] = city
                return cache
            return {
                "ok": False,
                "city": city,
                "error": "Cuaca sedang tidak dapat diperbarui. Coba lagi sebentar.",
                "stale": True,
            }

        with self._lock:
            self._last_attempt = now
        try:
            result = self._fetch(lat, lon)
            result["cached"] = False
            with self._lock:
                self._cache = result
            atomic_write_json(self.cache_path, result)
            return result
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            if cache:
                cache["cached"] = True
                cache["stale"] = True
                cache["city"] = city
                cache["error"] = f"Koneksi cuaca gagal: {exc}"
                return cache
            return {
                "ok": False,
                "city": city,
                "error": "Tidak ada koneksi internet dan belum ada data cuaca tersimpan.",
                "stale": True,
            }

    def search_city(self, query: str) -> list[dict[str, Any]]:
        query = (query or "").strip()
        if not query:
            return []
        params = urllib.parse.urlencode(
            {"name": query, "count": 6, "language": "id", "format": "json"}
        )
        url = "https://geocoding-api.open-meteo.com/v1/search?" + params
        request = urllib.request.Request(
            url, headers={"User-Agent": "JARVIS-AI/1.0 (+lokal)"}
        )
        try:
            with urllib.request.urlopen(request, timeout=7) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return []
        results = []
        for item in payload.get("results", [])[:6]:
            results.append(
                {
                    "name": item.get("name"),
                    "country": item.get("country"),
                    "admin1": item.get("admin1"),
                    "lat": item.get("latitude"),
                    "lon": item.get("longitude"),
                    "timezone": item.get("timezone"),
                }
            )
        return results

    def summary(self, data: dict[str, Any] | None = None) -> str:
        data = data or self.current()
        if not data or not data.get("ok"):
            return data.get("error", "Cuaca tidak tersedia.") if data else "Cuaca tidak tersedia."
        parts = [
            f"{data.get('icon', '🌡️')} {data.get('description', 'Cuaca')} di "
            f"{data.get('city', 'lokasi Anda')}",
            f"suhu {data.get('temperature')}°C (terasa {data.get('feels_like')}°C)",
            f"kelembapan {data.get('humidity')}%",
            f"angin {data.get('wind')} km/jam",
        ]
        if data.get("max") is not None and data.get("min") is not None:
            parts.append(f"perkiraan {data.get('min')}–{data.get('max')}°C")
        if data.get("rain_chance") is not None:
            parts.append(f"peluang hujan {data.get('rain_chance')}%")
        if data.get("stale"):
            parts.append("(data tersimpan, koneksi sedang terganggu)")
        return ", ".join(parts) + "."
