"""Konfigurasi JARVIS: nilai bawaan, validasi, dan penyimpanan."""

from __future__ import annotations

import copy
import os
import threading
from pathlib import Path
from typing import Any

from .store import atomic_write_json, read_json

DEFAULT_CONFIG: dict[str, Any] = {
    "assistant_name": "JARVIS",
    "user_name": "Tuan",
    "language": "id",
    "timezone": "Asia/Jakarta",
    "wake_word": "jarvis",
    "voice": {
        "enabled": True,
        "auto_speak": True,
        "rate": 1.0,
        "pitch": 0.9,
        "volume": 1.0,
        "lang": "id-ID",
    },
    "ai": {
        "mode": "auto",  # auto | offline | ollama | openai
        "ollama_url": "http://127.0.0.1:11434",
        "ollama_model": "",
        "ollama_vision_model": "",
        "openai_base": "https://api.openai.com/v1",
        "openai_key": "",
        "openai_model": "gpt-4o-mini",
        "temperature": 0.7,
        "max_history": 10,
        "timeout": 60,
    },
    "vision": {
        "enabled": True,
        "ai_describe": False,
        "analyze_interval_ms": 1500,
        "motion_sensitivity": 28,
    },
    "home": {
        "ha_url": "",
        "ha_token": "",
        "demo": True,
        "sync_interval": 30,
    },
    "weather": {
        "city": "Jakarta",
        "lat": -6.2088,
        "lon": 106.8456,
        "units": "metric",
        "cache_minutes": 10,
    },
    "ui": {
        "theme": "arc",
        "reduced_motion": False,
        "show_console": True,
    },
    "version": 1,
}

_SECRET_PATHS = {
    ("ai", "openai_key"): "openai_key_set",
    ("home", "ha_token"): "ha_token_set",
}

_ALLOWED_MODES = {"auto", "offline", "ollama", "openai"}


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if key not in result:
            continue
        if isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _clip(value: Any, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))


def _text(value: Any, fallback: str = "", limit: int = 500) -> str:
    if not isinstance(value, str):
        return fallback
    return value.strip()[:limit]


def _validate(raw: dict[str, Any]) -> dict[str, Any]:
    cfg = _deep_merge(DEFAULT_CONFIG, raw if isinstance(raw, dict) else {})

    cfg["assistant_name"] = _text(cfg.get("assistant_name"), "JARVIS", 32) or "JARVIS"
    cfg["user_name"] = _text(cfg.get("user_name"), "Tuan", 48) or "Tuan"
    cfg["language"] = "id" if _text(cfg.get("language"), "id", 8).lower() != "en" else "en"
    cfg["timezone"] = _text(cfg.get("timezone"), "Asia/Jakarta", 64) or "Asia/Jakarta"
    cfg["wake_word"] = _text(cfg.get("wake_word"), "jarvis", 32).lower() or "jarvis"

    voice = cfg["voice"]
    voice["enabled"] = bool(voice.get("enabled", True))
    voice["auto_speak"] = bool(voice.get("auto_speak", True))
    voice["rate"] = _clip(voice.get("rate"), 0.5, 2.0, 1.0)
    voice["pitch"] = _clip(voice.get("pitch"), 0.3, 2.0, 0.9)
    voice["volume"] = _clip(voice.get("volume"), 0.0, 1.0, 1.0)
    voice["lang"] = _text(voice.get("lang"), "id-ID", 16) or "id-ID"

    ai = cfg["ai"]
    mode = _text(ai.get("mode"), "auto", 16).lower()
    ai["mode"] = mode if mode in _ALLOWED_MODES else "auto"
    ai["ollama_url"] = _text(ai.get("ollama_url"), "http://127.0.0.1:11434", 300).rstrip("/")
    ai["ollama_model"] = _text(ai.get("ollama_model"), "", 120)
    ai["ollama_vision_model"] = _text(ai.get("ollama_vision_model"), "", 120)
    ai["openai_base"] = _text(ai.get("openai_base"), "https://api.openai.com/v1", 300).rstrip("/")
    ai["openai_key"] = _text(ai.get("openai_key"), "", 500)
    ai["openai_model"] = _text(ai.get("openai_model"), "gpt-4o-mini", 120)
    ai["temperature"] = _clip(ai.get("temperature"), 0.0, 1.5, 0.7)
    ai["max_history"] = int(_clip(ai.get("max_history"), 0, 40, 10))
    ai["timeout"] = int(_clip(ai.get("timeout"), 5, 300, 60))

    vision = cfg["vision"]
    vision["enabled"] = bool(vision.get("enabled", True))
    vision["ai_describe"] = bool(vision.get("ai_describe", False))
    vision["analyze_interval_ms"] = int(_clip(vision.get("analyze_interval_ms"), 500, 15000, 1500))
    vision["motion_sensitivity"] = int(_clip(vision.get("motion_sensitivity"), 5, 80, 28))

    home = cfg["home"]
    home["ha_url"] = _text(home.get("ha_url"), "", 300).rstrip("/")
    home["ha_token"] = _text(home.get("ha_token"), "", 1000)
    home["demo"] = bool(home.get("demo", True))
    home["sync_interval"] = int(_clip(home.get("sync_interval"), 5, 600, 30))

    weather = cfg["weather"]
    weather["city"] = _text(weather.get("city"), "Jakarta", 100) or "Jakarta"
    weather["lat"] = _clip(weather.get("lat"), -90, 90, -6.2088)
    weather["lon"] = _clip(weather.get("lon"), -180, 180, 106.8456)
    weather["units"] = "metric" if _text(weather.get("units"), "metric", 16) != "imperial" else "imperial"
    weather["cache_minutes"] = int(_clip(weather.get("cache_minutes"), 1, 120, 10))

    ui = cfg["ui"]
    ui["theme"] = _text(ui.get("theme"), "arc", 24) or "arc"
    ui["reduced_motion"] = bool(ui.get("reduced_motion", False))
    ui["show_console"] = bool(ui.get("show_console", True))

    cfg["version"] = 1
    return cfg


class Config:
    """Konfigurasi yang bisa dibaca/diubah dari UI dan disimpan lokal."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._lock = threading.RLock()
        raw = read_json(self.path, DEFAULT_CONFIG)
        self._data = _validate(raw)
        if not self.path.exists():
            atomic_write_json(self.path, self._data)

    def all(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def get(self, path: str | tuple[str, ...], default: Any = None) -> Any:
        keys = path.split(".") if isinstance(path, str) else path
        with self._lock:
            node: Any = self._data
            for key in keys:
                if not isinstance(node, dict) or key not in node:
                    return default
                node = node[key]
            return copy.deepcopy(node)

    def public(self) -> dict[str, Any]:
        """Salinan aman untuk dikirim ke browser (tanpa kunci rahasia)."""
        with self._lock:
            out = copy.deepcopy(self._data)
        for (section, key), flag in _SECRET_PATHS.items():
            value = out.get(section, {}).get(key, "")
            out[section][key] = ""
            out[section][flag] = bool(value)
        return out

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("Konfigurasi harus berupa objek JSON")
        with self._lock:
            cleaned: dict[str, Any] = {}
            for section, value in patch.items():
                if section not in DEFAULT_CONFIG:
                    continue
                if isinstance(value, dict) and isinstance(DEFAULT_CONFIG[section], dict):
                    cleaned[section] = {}
                    for key, item in value.items():
                        if key not in DEFAULT_CONFIG[section]:
                            continue
                        # Kunci rahasia kosong / bertopeng berarti "jangan ubah".
                        if (section, key) in _SECRET_PATHS:
                            if item in ("", None, "********", "••••••••"):
                                continue
                        cleaned[section][key] = item
                else:
                    cleaned[section] = value
            merged = _deep_merge(self._data, cleaned)
            self._data = _validate(merged)
            atomic_write_json(self.path, self._data)
            return self.public()

    def set(self, path: str, value: Any) -> dict[str, Any]:
        section, _, key = path.partition(".")
        if not key:
            return self.update({section: value})
        return self.update({section: {key: value}})

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._data = copy.deepcopy(DEFAULT_CONFIG)
            atomic_write_json(self.path, self._data)
            return self.public()

    def data_dir(self) -> Path:
        return self.path.parent
