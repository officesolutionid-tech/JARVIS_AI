"""Perangkat rumah: mode demo lokal + integrasi Home Assistant opsional."""

from __future__ import annotations

import difflib
import json
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .store import JsonStore

DEMO_DEVICES: list[dict[str, Any]] = [
    {
        "id": "lampu-ruang-tamu",
        "name": "Lampu Ruang Tamu",
        "room": "Ruang Tamu",
        "type": "light",
        "on": False,
        "level": 80,
        "aliases": ["lampu tamu", "lampu utama", "lampu ruang tamu"],
    },
    {
        "id": "lampu-kamar",
        "name": "Lampu Kamar",
        "room": "Kamar",
        "type": "light",
        "on": False,
        "level": 60,
        "aliases": ["lampu kamar tidur", "lampu tidur"],
    },
    {
        "id": "lampu-dapur",
        "name": "Lampu Dapur",
        "room": "Dapur",
        "type": "light",
        "on": False,
        "level": 100,
        "aliases": ["lampu masak"],
    },
    {
        "id": "kipas-angin",
        "name": "Kipas Angin",
        "room": "Ruang Tamu",
        "type": "fan",
        "on": False,
        "level": 50,
        "aliases": ["kipas", "fan"],
    },
    {
        "id": "ac-kamar",
        "name": "AC Kamar",
        "room": "Kamar",
        "type": "ac",
        "on": False,
        "temperature": 24,
        "aliases": ["ac", "pendingin", "air conditioner"],
    },
    {
        "id": "tv-ruang-tamu",
        "name": "TV Ruang Tamu",
        "room": "Ruang Tamu",
        "type": "tv",
        "on": False,
        "aliases": ["tv", "televisi"],
    },
    {
        "id": "colokan-meja",
        "name": "Colokan Meja",
        "room": "Kerja",
        "type": "plug",
        "on": False,
        "aliases": ["colokan", "stopkontak", "power strip"],
    },
]

DOMAIN_TYPE = {
    "light": "light",
    "switch": "plug",
    "input_boolean": "switch",
    "fan": "fan",
    "climate": "ac",
    "media_player": "tv",
}

TYPE_WORDS = {
    "light": ["lampu", "light", "lampu"],
    "fan": ["kipas", "fan"],
    "ac": ["ac", "pendingin", "climate"],
    "tv": ["tv", "televisi", "media"],
    "plug": ["colokan", "stopkontak", "switch", "plug"],
    "switch": ["saklar", "switch"],
}

STOP_WORDS = {
    "nyalakan",
    "hidupkan",
    "onkan",
    "turn",
    "on",
    "matikan",
    "padamkan",
    "offkan",
    "off",
    "atur",
    "set",
    "ubah",
    "jadikan",
    "jadi",
    "ke",
    "menjadi",
    "semua",
    "seluruh",
    "yang",
    "di",
    "dalam",
    "tolong",
    "dong",
    "ya",
    "please",
    "the",
    "perangkat",
    "rumah",
    "untuk",
    "saya",
    "aku",
}


def _slug(value: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return text or "perangkat"


def _normalize(value: str) -> str:
    text = (value or "").lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class SmartHome:
    def __init__(self, config, store: JsonStore):
        self.config = config
        self.store = store
        self._lock = threading.RLock()
        self._ha_cache: list[dict[str, Any]] = []
        self._ha_at = 0.0
        self.last_error: str | None = None
        self.seed()

    # --------------------------------------------------------------- demo
    def seed(self) -> None:
        if self.store.read():
            return
        devices = []
        for item in DEMO_DEVICES:
            device = dict(item)
            device.setdefault("source", "demo")
            device.setdefault("available", True)
            devices.append(device)
        self.store.write(devices)

    def local_devices(self) -> list[dict[str, Any]]:
        devices = self.store.read()
        return devices if isinstance(devices, list) else []

    def _save_local(self, devices: list[dict[str, Any]]) -> None:
        self.store.write(devices)

    # --------------------------------------------------------- Home Assistant
    def ha_configured(self) -> bool:
        return bool(self.config.get("home.ha_url") and self.config.get("home.ha_token"))

    def _ha_request(self, path: str, method: str = "GET", payload: dict | None = None) -> Any:
        base = str(self.config.get("home.ha_url", "")).rstrip("/")
        token = str(self.config.get("home.ha_token", ""))
        if not base or not token:
            raise RuntimeError("Home Assistant belum dikonfigurasi")
        url = base + path
        body = None
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "JARVIS-AI/1.0",
        }
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=7) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:200]
            raise RuntimeError(f"Home Assistant HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Home Assistant tidak dapat dihubungi: {exc}") from exc

    def _ha_devices(self) -> list[dict[str, Any]]:
        states = self._ha_request("/api/states")
        if not isinstance(states, list):
            raise RuntimeError("Respons Home Assistant tidak valid")
        devices: list[dict[str, Any]] = []
        for state in states:
            entity_id = str(state.get("entity_id", ""))
            domain = entity_id.split(".", 1)[0]
            if domain not in DOMAIN_TYPE:
                continue
            attributes = state.get("attributes") or {}
            name = attributes.get("friendly_name") or entity_id.split(".", 1)[1].replace("_", " ").title()
            raw_state = str(state.get("state", "off")).lower()
            device: dict[str, Any] = {
                "id": entity_id,
                "entity_id": entity_id,
                "name": name,
                "room": attributes.get("area_id") or attributes.get("room") or "",
                "type": DOMAIN_TYPE.get(domain, "switch"),
                "source": "home_assistant",
                "available": raw_state not in {"unavailable", "unknown"},
                "on": raw_state not in {"off", "unavailable", "unknown", "idle", "standby"},
                "aliases": [entity_id.replace(".", " ").replace("_", " ")],
            }
            if domain == "light":
                brightness = attributes.get("brightness")
                if isinstance(brightness, (int, float)):
                    device["level"] = round(float(brightness) / 255 * 100)
                else:
                    device["level"] = 100
            elif domain == "fan":
                percentage = attributes.get("percentage")
                if isinstance(percentage, (int, float)):
                    device["level"] = round(float(percentage))
            elif domain == "climate":
                temperature = attributes.get("temperature")
                if isinstance(temperature, (int, float)):
                    device["temperature"] = round(float(temperature), 1)
                device["current_temperature"] = attributes.get("current_temperature")
                device["on"] = raw_state not in {"off", "unavailable", "unknown"}
            devices.append(device)
        return devices

    def sync(self, force: bool = True) -> dict[str, Any]:
        if not self.ha_configured():
            return {"ok": True, "source": "demo", "count": len(self.local_devices()), "error": None}
        now = time.time()
        interval = int(self.config.get("home.sync_interval", 30))
        with self._lock:
            if not force and self._ha_cache and now - self._ha_at < interval:
                return {"ok": True, "source": "home_assistant", "count": len(self._ha_cache), "error": None}
        try:
            devices = self._ha_devices()
            with self._lock:
                self._ha_cache = devices
                self._ha_at = now
                self.last_error = None
            return {"ok": True, "source": "home_assistant", "count": len(devices), "error": None}
        except RuntimeError as exc:
            with self._lock:
                self.last_error = str(exc)
            return {"ok": False, "source": "home_assistant", "count": len(self._ha_cache), "error": str(exc)}

    def devices(self, force: bool = False) -> list[dict[str, Any]]:
        if self.ha_configured():
            self.sync(force=force)
            with self._lock:
                if self._ha_cache:
                    return [dict(item) for item in self._ha_cache]
                if self.last_error:
                    # Tampilkan demo sebagai fallback agar UI tidak kosong.
                    return self.local_devices()
        return self.local_devices()

    def source(self) -> str:
        return "home_assistant" if self.ha_configured() else "demo"

    # --------------------------------------------------------------- resolve
    @staticmethod
    def _type_words(query: str) -> set[str]:
        found: set[str] = set()
        for device_type, words in TYPE_WORDS.items():
            if any(word in query for word in words):
                found.add(device_type)
        return found

    def resolve(self, query: str) -> list[dict[str, Any]]:
        raw = _normalize(query)
        if not raw:
            return []
        devices = self.devices()
        if not devices:
            return []

        tokens = [token for token in raw.split() if token not in STOP_WORDS and len(token) > 1]
        cleaned = " ".join(tokens) or raw
        type_filter = self._type_words(raw)
        wants_all = any(word in raw.split() for word in ("semua", "seluruh", "all"))

        candidates = devices
        if type_filter:
            candidates = [d for d in devices if d.get("type") in type_filter]
        if not candidates:
            candidates = devices

        if wants_all:
            return candidates

        scored: list[tuple[float, dict[str, Any]]] = []
        for device in candidates:
            haystack = _normalize(
                " ".join(
                    [
                        str(device.get("name", "")),
                        str(device.get("room", "")),
                        str(device.get("type", "")),
                        " ".join(device.get("aliases") or []),
                        str(device.get("entity_id", "")),
                    ]
                )
            )
            words = haystack.split()
            score = 0.0
            matched = False
            for token in tokens:
                if token in haystack:
                    score += 4.0
                    matched = True
                    continue
                # Pencocokan fuzzy hanya untuk salah ketik ringan; kata yang
                # sama sekali berbeda tidak boleh menyalakan perangkat lain.
                best_ratio = 0.0
                for word in words:
                    if len(word) < 3:
                        continue
                    ratio = difflib.SequenceMatcher(None, token, word).ratio()
                    if ratio > best_ratio:
                        best_ratio = ratio
                if best_ratio >= 0.72:
                    score += best_ratio * 4.0
                    matched = True
            if not matched:
                continue
            if cleaned and cleaned in haystack:
                score += 6.0
            if type_filter and device.get("type") in type_filter:
                score += 2.0
            scored.append((score, device))

        scored.sort(key=lambda item: item[0], reverse=True)
        if not scored:
            return []
        best_score = scored[0][0]
        if best_score < 1.5:
            return []
        best = [device for score, device in scored if score >= best_score - 0.75]
        if wants_all or (type_filter and len(tokens) <= 1):
            return best
        return best[:1]

    # ---------------------------------------------------------------- control
    def _domain_service(self, device: dict[str, Any], action: str) -> tuple[str, str]:
        entity_id = str(device.get("entity_id") or device.get("id"))
        domain = entity_id.split(".", 1)[0] if "." in entity_id else "switch"
        if device.get("type") == "ac":
            domain = "climate"
        if action == "on":
            return domain, "turn_on"
        if action == "off":
            return domain, "turn_off"
        return domain, "toggle"

    def set_device(
        self,
        device: dict[str, Any],
        on: bool | None = None,
        level: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        updated = dict(device)
        if device.get("source") == "home_assistant" and device.get("entity_id"):
            payload: dict[str, Any] = {}
            if on is not None:
                action = "on" if on else "off"
                domain, service = self._domain_service(device, action)
                if level is not None and domain == "light" and on:
                    payload["brightness_pct"] = max(1, min(100, int(level)))
                    updated["level"] = max(1, min(100, int(level)))
                elif level is not None and domain == "fan" and on:
                    payload["percentage"] = max(0, min(100, int(level)))
                    updated["level"] = max(0, min(100, int(level)))
                if temperature is not None and domain == "climate":
                    self._ha_request(
                        f"/api/services/{domain}/set_temperature",
                        "POST",
                        {"entity_id": device["entity_id"], "temperature": temperature},
                    )
                    updated["temperature"] = temperature
                self._ha_request(
                    f"/api/services/{domain}/{service}",
                    "POST",
                    {"entity_id": device["entity_id"], **payload},
                )
                updated["on"] = bool(on)
            elif level is not None:
                domain, _ = self._domain_service(device, "on")
                if domain == "light":
                    self._ha_request(
                        "/api/services/light/turn_on",
                        "POST",
                        {
                            "entity_id": device["entity_id"],
                            "brightness_pct": max(1, min(100, int(level))),
                        },
                    )
                    updated["on"] = True
                    updated["level"] = int(level)
                elif domain == "fan":
                    self._ha_request(
                        "/api/services/fan/set_percentage",
                        "POST",
                        {"entity_id": device["entity_id"], "percentage": max(0, min(100, int(level)))},
                    )
                    updated["level"] = int(level)
            elif temperature is not None:
                domain, _ = self._domain_service(device, "on")
                if domain == "climate":
                    self._ha_request(
                        "/api/services/climate/set_temperature",
                        "POST",
                        {"entity_id": device["entity_id"], "temperature": temperature},
                    )
                    updated["temperature"] = temperature
            with self._lock:
                for index, item in enumerate(self._ha_cache):
                    if item.get("id") == device.get("id"):
                        self._ha_cache[index] = updated
                        break
            return updated

        # Perangkat demo disimpan lokal.
        devices = self.local_devices()
        for index, item in enumerate(devices):
            if item.get("id") != device.get("id"):
                continue
            if on is not None:
                item["on"] = bool(on)
            if level is not None:
                item["level"] = max(0, min(100, int(level)))
                if on is None:
                    item["on"] = True
            if temperature is not None:
                item["temperature"] = max(16, min(30, float(temperature)))
            item["updated"] = time.time()
            devices[index] = item
            updated = dict(item)
            break
        self._save_local(devices)
        return updated

    def toggle(self, device_id: str) -> dict[str, Any] | None:
        for device in self.devices():
            if device.get("id") == device_id or device.get("entity_id") == device_id:
                return self.set_device(device, on=not bool(device.get("on")))
        return None

    def set_many(
        self,
        devices: list[dict[str, Any]],
        on: bool | None = None,
        level: int | None = None,
        temperature: float | None = None,
    ) -> list[dict[str, Any]]:
        results = []
        for device in devices:
            try:
                results.append(self.set_device(device, on=on, level=level, temperature=temperature))
            except RuntimeError as exc:
                self.last_error = str(exc)
                results.append({**device, "error": str(exc)})
        return results

    # -------------------------------------------------------------- add/remove
    def add_device(
        self,
        name: str,
        device_type: str = "switch",
        room: str = "",
        aliases: list[str] | None = None,
    ) -> dict[str, Any]:
        name = (name or "").strip()
        if not name:
            raise ValueError("Nama perangkat wajib diisi")
        device_type = (device_type or "switch").strip().lower()
        if device_type not in {"light", "fan", "ac", "tv", "plug", "switch"}:
            device_type = "switch"
        devices = self.local_devices()
        base_id = _slug(name)
        existing = {item.get("id") for item in devices}
        device_id = base_id
        counter = 2
        while device_id in existing:
            device_id = f"{base_id}-{counter}"
            counter += 1
        device = {
            "id": device_id,
            "name": name,
            "room": (room or "").strip(),
            "type": device_type,
            "on": False,
            "level": 80 if device_type in {"light", "fan"} else None,
            "temperature": 24 if device_type == "ac" else None,
            "aliases": aliases or [],
            "source": "demo",
            "available": True,
        }
        devices.append(device)
        self._save_local(devices)
        return device

    def remove_device(self, device_id: str) -> bool:
        devices = self.local_devices()
        filtered = [item for item in devices if item.get("id") != device_id]
        if len(filtered) == len(devices):
            return False
        self._save_local(filtered)
        return True

    # ------------------------------------------------------------------ text
    def summary(self) -> str:
        devices = self.devices()
        if not devices:
            return "Belum ada perangkat yang terdaftar."
        on = [d for d in devices if d.get("on")]
        off = [d for d in devices if not d.get("on")]
        text = f"{len(devices)} perangkat terdaftar: {len(on)} menyala, {len(off)} mati."
        if on:
            text += " Menyala: " + ", ".join(str(d.get("name")) for d in on[:6]) + "."
        return text

    def describe_device(self, device: dict[str, Any]) -> str:
        name = device.get("name", "Perangkat")
        if device.get("on"):
            extra = ""
            if device.get("type") == "light" and device.get("level") is not None:
                extra = f" pada {device.get('level')}%"
            elif device.get("type") == "ac" and device.get("temperature") is not None:
                extra = f" pada {device.get('temperature')}°C"
            return f"{name} menyala{extra}."
        return f"{name} mati."


def devices_json(devices: list[dict[str, Any]]) -> str:
    return json.dumps(devices, ensure_ascii=False)
