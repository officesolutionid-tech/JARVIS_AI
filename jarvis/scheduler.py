"""Pengingat lokal dengan thread penjadwal sederhana."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any

from .store import JsonStore


def local_now(config) -> datetime:
    timezone_name = config.get("timezone", "Asia/Jakarta")
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(timezone_name))
    except Exception:
        return datetime.now().astimezone()


def parse_due(value: str) -> datetime:
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    due = datetime.fromisoformat(text)
    if due.tzinfo is None:
        due = due.astimezone()
    return due


class ReminderScheduler:
    def __init__(self, store: JsonStore, config):
        self.store = store
        self.config = config
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._events: list[dict[str, Any]] = []
        self._seq = 0
        self._last_check = 0.0

    # ------------------------------------------------------------------ CRUD
    def list(self, include_fired: bool = True) -> list[dict[str, Any]]:
        items = self.store.read()
        if not isinstance(items, list):
            return []
        if not include_fired:
            items = [item for item in items if not item.get("fired")]
        return sorted(items, key=lambda item: str(item.get("due", "")))

    def add(self, text: str, due: datetime | str, repeat: str = "none") -> dict[str, Any]:
        text = (text or "Pengingat").strip()[:300] or "Pengingat"
        due_dt = parse_due(due) if isinstance(due, str) else due
        if due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=local_now(self.config).tzinfo)
        repeat = repeat if repeat in {"none", "daily", "weekly"} else "none"
        reminder = {
            "id": uuid.uuid4().hex[:10],
            "text": text,
            "due": due_dt.isoformat(),
            "created": local_now(self.config).isoformat(),
            "repeat": repeat,
            "fired": False,
            "fired_at": None,
        }
        with self._lock:
            items = self.store.read()
            if not isinstance(items, list):
                items = []
            items.append(reminder)
            self.store.write(items)
        return reminder

    def remove(self, reminder_id: str) -> bool:
        with self._lock:
            items = self.store.read()
            if not isinstance(items, list):
                return False
            filtered = [item for item in items if item.get("id") != reminder_id]
            if len(filtered) == len(items):
                return False
            self.store.write(filtered)
            return True

    def clear_fired(self) -> int:
        with self._lock:
            items = self.store.read()
            if not isinstance(items, list):
                return 0
            filtered = [item for item in items if not item.get("fired")]
            removed = len(items) - len(filtered)
            self.store.write(filtered)
            return removed

    # ---------------------------------------------------------------- events
    def events(self, after: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(event) for event in self._events if int(event.get("seq", 0)) > int(after)]

    def _emit(self, kind: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._seq += 1
            event = {
                "seq": self._seq,
                "type": kind,
                "at": local_now(self.config).isoformat(),
                "payload": payload,
            }
            self._events.append(event)
            if len(self._events) > 100:
                self._events = self._events[-100:]

    # ----------------------------------------------------------------- check
    def check_due(self, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or local_now(self.config)
        fired_now: list[dict[str, Any]] = []
        with self._lock:
            items = self.store.read()
            if not isinstance(items, list):
                return []
            changed = False
            for item in items:
                if item.get("fired"):
                    continue
                try:
                    due = parse_due(item.get("due", ""))
                except (ValueError, TypeError):
                    continue
                if due > now:
                    continue
                item["fired"] = True
                item["fired_at"] = now.isoformat()
                fired_now.append(dict(item))
                changed = True
                repeat = item.get("repeat", "none")
                if repeat in {"daily", "weekly"}:
                    delta = timedelta(days=1 if repeat == "daily" else 7)
                    next_due = due + delta
                    while next_due <= now:
                        next_due += delta
                    items.append(
                        {
                            "id": uuid.uuid4().hex[:10],
                            "text": item.get("text", "Pengingat"),
                            "due": next_due.isoformat(),
                            "created": now.isoformat(),
                            "repeat": repeat,
                            "fired": False,
                            "fired_at": None,
                            "parent": item.get("id"),
                        }
                    )
            if changed:
                self.store.write(items)
        for reminder in fired_now:
            self._emit("reminder", {"reminder": reminder})
        return fired_now

    # ------------------------------------------------------------------ loop
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="jarvis-reminder", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.wait(1.0):
            try:
                self.check_due()
            except Exception:
                # Penjadwal tidak boleh mematikan server.
                time.sleep(1.0)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def next_due(self) -> dict[str, Any] | None:
        pending = [item for item in self.list() if not item.get("fired")]
        return pending[0] if pending else None

    def summary(self) -> str:
        pending = [item for item in self.list() if not item.get("fired")]
        if not pending:
            return "Tidak ada pengingat aktif."
        first = pending[0]
        return f"{len(pending)} pengingat aktif. Berikutnya: {first.get('text')}."
