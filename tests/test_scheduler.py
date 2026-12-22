"""Unit test untuk penjadwal pengingat lokal."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.config import Config
from jarvis.scheduler import ReminderScheduler, local_now, parse_due
from jarvis.store import JsonStore


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.config = Config(self.dir / "config.json")
        self.store = JsonStore(self.dir / "reminders.json", [])
        self.scheduler = ReminderScheduler(self.store, self.config)

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_list_sort_remove(self):
        later = datetime.now(timezone.utc) + timedelta(hours=2)
        sooner = datetime.now(timezone.utc) + timedelta(minutes=5)
        r2 = self.scheduler.add("minum", later, repeat="daily")
        r1 = self.scheduler.add("   ", sooner, repeat="weekly")
        self.assertEqual(r1["text"], "Pengingat")
        self.assertEqual(r2["repeat"], "daily")
        self.assertEqual(r1["repeat"], "weekly")
        listed = self.scheduler.list()
        self.assertEqual([r["text"] for r in listed], ["Pengingat", "minum"])
        self.assertFalse(listed[0]["fired"])
        self.assertEqual(self.scheduler.next_due()["id"], r1["id"])
        self.assertTrue(self.scheduler.remove(r2["id"]))
        self.assertFalse(self.scheduler.remove("tidak-ada"))
        self.assertEqual(len(self.scheduler.list()), 1)

    def test_repeat_invalid_becomes_none_and_text_truncated(self):
        r = self.scheduler.add("x" * 500, datetime.now(timezone.utc) + timedelta(minutes=1), repeat="yearly")
        self.assertEqual(r["repeat"], "none")
        self.assertEqual(len(r["text"]), 300)

    def test_check_due_marks_fired_emits_event_and_creates_repeat(self):
        base = datetime(2026, 1, 10, 8, 0, tzinfo=timezone.utc)
        past = self.scheduler.add("obat", base, repeat="none")
        daily = self.scheduler.add("olahraga", base, repeat="daily")
        future = self.scheduler.add("nanti", base + timedelta(days=2), repeat="none")
        fired = self.scheduler.check_due(now=base + timedelta(hours=1))
        ids = {item["id"] for item in fired}
        self.assertEqual(ids, {past["id"], daily["id"]})
        items = self.scheduler.list()
        by_id = {item["id"]: item for item in items}
        self.assertTrue(by_id[past["id"]]["fired"])
        self.assertTrue(by_id[daily["id"]]["fired"])
        self.assertIsNotNone(by_id[daily["id"]]["fired_at"])
        self.assertFalse(by_id[future["id"]]["fired"])
        # Pengulangan harian membuat pengingat baru untuk hari berikutnya.
        children = [item for item in items if item.get("parent") == daily["id"]]
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0]["due"], (base + timedelta(days=1)).isoformat())
        self.assertFalse(children[0]["fired"])
        events = self.scheduler.events(0)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["type"], "reminder")
        self.assertEqual(events[0]["seq"], 1)
        self.assertGreater(events[1]["seq"], events[0]["seq"])
        self.assertEqual(self.scheduler.events(events[0]["seq"])[0]["seq"], events[1]["seq"])
        # check_due kedua tidak mengulang pengingat yang sudah berbunyi.
        again = self.scheduler.check_due(now=base + timedelta(hours=2))
        self.assertEqual(again, [])
        self.assertEqual(len(self.scheduler.events(0)), 2)

    def test_weekly_repeat(self):
        base = datetime(2026, 2, 1, 9, 0, tzinfo=timezone.utc)
        weekly = self.scheduler.add("arisan", base, repeat="weekly")
        self.scheduler.check_due(now=base + timedelta(minutes=5))
        children = [item for item in self.scheduler.list() if item.get("parent") == weekly["id"]]
        self.assertEqual(children[0]["due"], (base + timedelta(days=7)).isoformat())

    def test_invalid_due_skipped(self):
        self.store.write([{"id": "x", "text": "rusak", "due": "tidak-valid", "fired": False}])
        self.assertEqual(self.scheduler.check_due(now=datetime.now(timezone.utc) + timedelta(days=1)), [])

    def test_clear_fired_and_summary(self):
        now = datetime.now(timezone.utc)
        self.assertIn("Tidak ada", self.scheduler.summary())
        self.scheduler.add("minum", now - timedelta(minutes=1))
        self.scheduler.add("nanti", now + timedelta(hours=1))
        self.scheduler.check_due()
        self.assertIn("1 pengingat", self.scheduler.summary())
        self.assertEqual(self.scheduler.clear_fired(), 1)
        remaining = self.scheduler.list()
        self.assertEqual([r["text"] for r in remaining], ["nanti"])
        self.assertFalse(remaining[0]["fired"])

    def test_parse_due_naive_and_zulu(self):
        zulu = parse_due("2026-01-01T10:00:00Z")
        self.assertIsNotNone(zulu.tzinfo)
        self.assertEqual(zulu.utcoffset(), timedelta(0))
        naive = parse_due("2026-01-01T10:00:00")
        self.assertIsNotNone(naive.tzinfo)

    def test_start_stop_thread_safely(self):
        self.scheduler.start()
        self.scheduler.start()
        self.scheduler.stop()
        self.scheduler.stop()


if __name__ == "__main__":
    unittest.main()
