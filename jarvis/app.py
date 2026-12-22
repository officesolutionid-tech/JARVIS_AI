"""Aplikasi JARVIS: merangkai konfigurasi, penyimpanan, dan layanan."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from . import __app_name__, __version__
from .ai import AIEngine
from .brain import Brain
from .config import Config
from .scheduler import ReminderScheduler
from .smarthome import SmartHome
from .store import JsonStore
from .system import SystemMonitor
from .vision import VisionAnalyzer
from .weather import WeatherService

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"


class JarvisApp:
    def __init__(self, data_dir: Path | str | None = None):
        if data_dir is None:
            data_dir = os.environ.get("JARVIS_DATA") or (BASE_DIR / "data")
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.config = Config(self.data_dir / "config.json")
        self.history_store = JsonStore(self.data_dir / "history.json", [])
        self.notes_store = JsonStore(self.data_dir / "notes.json", [])
        self.facts_store = JsonStore(self.data_dir / "facts.json", [])
        self.reminders_store = JsonStore(self.data_dir / "reminders.json", [])
        self.devices_store = JsonStore(self.data_dir / "devices.json", [])
        self.logs_store = JsonStore(self.data_dir / "logs.json", [])

        self.system = SystemMonitor()
        self.weather = WeatherService(self.config, self.data_dir)
        self.smarthome = SmartHome(self.config, self.devices_store)
        self.scheduler = ReminderScheduler(self.reminders_store, self.config)
        self.ai = AIEngine(self.config)
        self.vision = VisionAnalyzer()
        self.brain = Brain(
            self.config,
            self.history_store,
            self.notes_store,
            self.facts_store,
            self.scheduler,
            self.smarthome,
            self.weather,
            self.system,
            self.ai,
        )
        self.started_at = time.time()
        self._started = False

    # --------------------------------------------------------------- lifecycle
    def start(self) -> None:
        if self._started:
            return
        self.scheduler.start()
        self._started = True
        self.log("sistem", f"{__app_name__} {__version__} dimulai")

    def stop(self) -> None:
        if self._started:
            self.scheduler.stop()
            self._started = False
            self.log("sistem", "JARVIS dihentikan")

    # ------------------------------------------------------------------- data
    def log(self, kind: str, text: str, meta: dict[str, Any] | None = None) -> None:
        entry = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "kind": kind,
            "text": text,
            "meta": meta or {},
        }

        def mutate(items):
            if not isinstance(items, list):
                items = []
            items.append(entry)
            return items[-500:]

        try:
            self.logs_store.update(mutate)
        except OSError:
            pass

    def logs(self, limit: int = 80) -> list[dict[str, Any]]:
        items = self.logs_store.read()
        return items[-limit:] if isinstance(items, list) else []

    def history(self, limit: int = 80) -> list[dict[str, Any]]:
        return self.brain.history_items(limit)

    def notes(self) -> list[dict[str, Any]]:
        items = self.notes_store.read()
        return items if isinstance(items, list) else []

    def facts(self) -> list[str]:
        items = self.facts_store.read()
        return [str(item) for item in items] if isinstance(items, list) else []

    def reminders(self, include_fired: bool = True) -> list[dict[str, Any]]:
        return self.scheduler.list(include_fired=include_fired)

    def devices(self, force: bool = False) -> list[dict[str, Any]]:
        return self.smarthome.devices(force=force)

    # ------------------------------------------------------------------ state
    def state(self) -> dict[str, Any]:
        snapshot = self.system.snapshot()
        ai_status = self.ai.status(probe=False)
        return {
            "ok": True,
            "app": __app_name__,
            "version": __version__,
            "started_at": self.started_at,
            "uptime": round(time.time() - self.started_at, 1),
            "config": self.config.public(),
            "system": snapshot,
            "weather": self.weather.cached(),
            "ai": ai_status,
            "devices": self.devices(force=False),
            "home": {
                "source": self.smarthome.source(),
                "error": self.smarthome.last_error,
            },
            "reminders": self.reminders(include_fired=False),
            "notes": self.notes()[-20:],
            "facts": self.facts(),
            "history": self.history(30),
            "events": self.scheduler.events(0)[-10:],
            "logs": self.logs(30),
        }

    # ------------------------------------------------------------------- chat
    def chat(self, text: str) -> dict[str, Any]:
        result = self.brain.chat(text)
        self.log("chat", text[:180], {"intent": result.get("intent"), "source": result.get("source")})
        return result

    def clear_history(self) -> None:
        self.brain.clear_history()
        self.log("chat", "Riwayat percakapan dibersihkan")

    # ------------------------------------------------------------------ notes
    def add_note(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("Catatan kosong")
        import uuid

        note = {
            "id": uuid.uuid4().hex[:10],
            "text": text[:2000],
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }

        def mutate(items):
            if not isinstance(items, list):
                items = []
            items.append(note)
            return items[-200:]

        self.notes_store.update(mutate)
        return note

    def remove_note(self, note_id: str) -> bool:
        removed = False

        def mutate(items):
            nonlocal removed
            if not isinstance(items, list):
                return []
            filtered = [item for item in items if item.get("id") != note_id]
            removed = len(filtered) != len(items)
            return filtered

        self.notes_store.update(mutate)
        return removed

    # ------------------------------------------------------------------ facts
    def add_fact(self, text: str) -> list[str]:
        text = (text or "").strip()
        if not text:
            raise ValueError("Memori kosong")
        self.brain._add_fact(text)
        return self.facts()

    def remove_fact(self, index: int) -> list[str]:
        def mutate(items):
            if not isinstance(items, list):
                return []
            if 0 <= index < len(items):
                items.pop(index)
            return items

        self.facts_store.update(mutate)
        return self.facts()

    # -------------------------------------------------------------- reminders
    def add_reminder(self, text: str, due: str, repeat: str = "none") -> dict[str, Any]:
        reminder = self.scheduler.add(text, due, repeat=repeat)
        self.log("pengingat", f"{text} @ {due}")
        return reminder

    def remove_reminder(self, reminder_id: str) -> bool:
        return self.scheduler.remove(reminder_id)

    # ----------------------------------------------------------------- vision
    def analyze_image(
        self,
        image: str,
        session: str = "",
        describe: bool = False,
        prompt: str = "",
    ) -> dict[str, Any]:
        sensitivity = int(self.config.get("vision.motion_sensitivity", 28))
        result = self.vision.analyze(
            image,
            session=session,
            sensitivity=sensitivity,
            ai=self.ai,
            describe=describe,
            prompt=prompt,
        )
        if result.get("ok"):
            self.log("vision", result.get("description", "")[:180])
        return result

    # --------------------------------------------------------------- settings
    def update_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        public = self.config.update(patch)
        self.log("konfigurasi", "Pengaturan diperbarui")
        return public

    def reset_config(self) -> dict[str, Any]:
        public = self.config.reset()
        self.log("konfigurasi", "Pengaturan dikembalikan ke bawaan")
        return public

    # --------------------------------------------------------------- backup
    def export_data(self) -> dict[str, Any]:
        return {
            "ok": True,
            "app": __app_name__,
            "version": __version__,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "config": self.config.public(),
            "history": self.history(500),
            "notes": self.notes(),
            "facts": self.facts(),
            "reminders": self.reminders(),
            "devices": self.smarthome.local_devices(),
        }

    def import_data(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Berkas cadangan tidak valid")
        if isinstance(payload.get("config"), dict):
            self.config.update(payload["config"])
        if isinstance(payload.get("history"), list):
            self.history_store.write(payload["history"][-500:])
        if isinstance(payload.get("notes"), list):
            self.notes_store.write(payload["notes"][-500:])
        if isinstance(payload.get("facts"), list):
            self.facts_store.write([str(item) for item in payload["facts"]][-100:])
        if isinstance(payload.get("reminders"), list):
            self.reminders_store.write(payload["reminders"][-500:])
        if isinstance(payload.get("devices"), list):
            self.devices_store.write(payload["devices"][-200:])
        self.log("backup", "Data dipulihkan dari cadangan")
        return {"ok": True}
