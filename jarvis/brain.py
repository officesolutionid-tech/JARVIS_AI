"""Otak JARVIS: router perintah luring + jembatan ke model AI hybrid."""

from __future__ import annotations

import ast
import math
import operator
import re
import uuid
from datetime import datetime, timedelta
from typing import Any

from .scheduler import local_now

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]

JOKES = [
    "Kenapa programmer suka kopi? Karena tanpa Java, hidup terasa kurang objektif.",
    "Saya bilang ke kamera: 'senyum dong'. Ia tetap diam. Rupanya mode luring.",
    "Ada AI yang ditanya 'apa kabar?'. Ia menjawab: 'Saya baik, terima kasih, Anda?'. Manusia pun kalah sopan.",
    "Kenapa robot tidak pernah panik? Karena semua masalah sudah di-cache.",
]

MATH_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
MATH_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
MATH_FUNCTIONS = {
    "sqrt": math.sqrt,
    "akar": math.sqrt,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
}


def normalize(text: str) -> str:
    text = (text or "").lower().strip()
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[^\w\s+\-*/%^().,:=?%°]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def format_number(value: float | int) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        return f"{int(value):,}".replace(",", ".")
    text = f"{float(value):,.4f}".rstrip("0").rstrip(".")
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise ValueError("Konstanta tidak diizinkan")
    if isinstance(node, ast.BinOp):
        op = MATH_BIN_OPS.get(type(node.op))
        if op is None:
            raise ValueError("Operator tidak diizinkan")
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or abs(left) > 1e6):
            raise ValueError("Pangkat terlalu besar")
        result = op(left, right)
        if abs(result) > 1e15:
            raise ValueError("Hasil terlalu besar")
        return result
    if isinstance(node, ast.UnaryOp):
        op = MATH_UNARY_OPS.get(type(node.op))
        if op is None:
            raise ValueError("Operator tidak diizinkan")
        return op(_safe_eval(node.operand))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in MATH_FUNCTIONS:
            raise ValueError("Fungsi tidak diizinkan")
        if node.keywords:
            raise ValueError("Argumen bernama tidak diizinkan")
        args = [_safe_eval(arg) for arg in node.args]
        return float(MATH_FUNCTIONS[node.func.id](*args))
    raise ValueError("Ekspresi tidak diizinkan")


class Brain:
    def __init__(
        self,
        config,
        history,
        notes,
        facts,
        scheduler,
        smarthome,
        weather,
        system,
        ai,
    ):
        self.config = config
        self.history = history
        self.notes = notes
        self.facts = facts
        self.scheduler = scheduler
        self.smarthome = smarthome
        self.weather = weather
        self.system = system
        self.ai = ai

    # ------------------------------------------------------------------ util
    def now(self) -> datetime:
        return local_now(self.config)

    def user_name(self) -> str:
        return str(self.config.get("user_name", "Tuan"))

    def assistant_name(self) -> str:
        return str(self.config.get("assistant_name", "JARVIS"))

    def _time_greeting(self) -> str:
        hour = self.now().hour
        if hour < 11:
            return "Selamat pagi"
        if hour < 15:
            return "Selamat siang"
        if hour < 18:
            return "Selamat sore"
        return "Selamat malam"

    def _date_text(self, now: datetime | None = None) -> str:
        now = now or self.now()
        return f"{HARI[now.weekday()]}, {now.day} {BULAN[now.month - 1]} {now.year}"

    def _time_text(self, now: datetime | None = None) -> str:
        now = now or self.now()
        return now.strftime("%H:%M")

    def _strip_wake(self, text: str) -> str:
        wake = re.escape(str(self.config.get("wake_word", "jarvis")))
        pattern = rf"^(?:hey|hai|ok|oke|halo)?\s*{wake}\b[\s,.:!-]*"
        if not re.match(pattern, text.strip(), flags=re.IGNORECASE):
            return text.strip()
        return re.sub(pattern, "", text.strip(), flags=re.IGNORECASE).strip()

    def _add_history(self, role: str, text: str, source: str = "offline", intent: str = "") -> dict[str, Any]:
        entry = {
            "id": uuid.uuid4().hex[:10],
            "role": role,
            "text": text,
            "at": self.now().isoformat(),
            "source": source,
            "intent": intent,
        }
        def mutate(items):
            if not isinstance(items, list):
                items = []
            items.append(entry)
            return items[-200:]

        self.history.update(mutate)
        return entry

    def history_items(self, limit: int = 80) -> list[dict[str, Any]]:
        items = self.history.read()
        if not isinstance(items, list):
            return []
        return items[-limit:]

    def clear_history(self) -> None:
        self.history.write([])

    def _facts(self) -> list[str]:
        items = self.facts.read()
        return [str(item) for item in items] if isinstance(items, list) else []

    def _add_fact(self, text: str) -> None:
        text = text.strip()[:300]
        if not text:
            return
        def mutate(items):
            if not isinstance(items, list):
                items = []
            if text not in items:
                items.append(text)
            return items[-40:]
        self.facts.update(mutate)

    def _remove_fact(self, text: str) -> bool:
        removed = False
        def mutate(items):
            nonlocal removed
            if not isinstance(items, list):
                return []
            filtered = [item for item in items if text.lower() not in str(item).lower()]
            removed = len(filtered) != len(items)
            return filtered
        self.facts.update(mutate)
        return removed

    # ---------------------------------------------------------------- public
    def chat(self, text: str, source: str = "ui") -> dict[str, Any]:
        raw = (text or "").strip()
        if not raw:
            return {
                "reply": "Saya siap. Silakan ucapkan atau ketik perintah, Tuan.",
                "intent": "empty",
                "source": "offline",
                "actions": [],
            }
        cleaned = self._strip_wake(raw)
        self._add_history("user", cleaned or raw, source="user")

        result = self._greeting() if not cleaned else self._route(cleaned)
        if result is None:
            result = self._ai_or_fallback(cleaned)

        result.setdefault("actions", [])
        result.setdefault("data", {})
        self._add_history(
            "assistant",
            result.get("reply", ""),
            source=result.get("source", "offline"),
            intent=result.get("intent", ""),
        )
        return result

    # ---------------------------------------------------------------- router
    def _route(self, text: str) -> dict[str, Any] | None:
        low = normalize(text)

        # Salam di awal kalimat: "halo jarvis, nyalakan lampu".
        greeting_only = self._strip_greeting(low)
        if greeting_only is not None:
            if greeting_only:
                low = greeting_only
            else:
                return self._greeting()

        for handler in (
            self._reminder,
            self._notes,
            self._memory,
            self._vision,
            self._smarthome,
            self._system,
            self._weather,
            self._math,
            self._time,
            self._identity,
            self._capabilities,
            self._thanks,
            self._goodbye,
            self._joke,
            self._affirmation,
        ):
            result = handler(low)
            if result is not None:
                return result
        return None

    def _strip_greeting(self, low: str) -> str | None:
        patterns = [
            r"^(selamat pagi|selamat siang|selamat sore|selamat malam|good morning|good evening)\b[\s,!.-]*(.*)$",
            r"^(halo|hallo|hai|hi|hey|hello)\b[\s,!.-]*(.*)$",
            r"^(apa kabar|bagaimana kabarmu|gimana kabar)\b[\s,!?.-]*(.*)$",
        ]
        for pattern in patterns:
            match = re.match(pattern, low)
            if match:
                if len(match.groups()) == 2:
                    return match.group(2).strip()
                return ""
        return None

    # --------------------------------------------------------------- intents
    def _greeting(self, low: str | None = None) -> dict[str, Any]:
        now = self.now()
        return {
            "reply": (
                f"{self._time_greeting()}, {self.user_name()}. "
                f"Sekarang {self._date_text(now)} pukul {self._time_text(now)}. "
                "Ada yang bisa saya bantu?"
            ),
            "intent": "greeting",
            "source": "offline",
            "actions": [{"type": "ui", "tab": "hud"}],
        }

    def _thanks(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(terima kasih|makasih|thanks|thank you|tq)\b", low):
            return None
        return {
            "reply": f"Sama-sama, {self.user_name()}. Senang bisa membantu.",
            "intent": "thanks",
            "source": "offline",
        }

    def _goodbye(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(selamat tinggal|sampai jumpa|goodbye|bye|selamat malam|tidur dulu)\b", low):
            return None
        if "selamat malam" in low and len(low.split()) > 3:
            return None
        return {
            "reply": f"Sampai jumpa, {self.user_name()}. Saya tetap siaga di sini.",
            "intent": "goodbye",
            "source": "offline",
        }

    def _affirmation(self, low: str) -> dict[str, Any] | None:
        if low not in {"oke", "ok", "siap", "baik", "baiklah", "yes", "ya", "yep", "mantap"}:
            return None
        return {
            "reply": "Baik, Tuan. Saya menunggu perintah berikutnya.",
            "intent": "affirmation",
            "source": "offline",
        }

    def _joke(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(lelucon|lucu|joke|bercanda|guyon)\b", low):
            return None
        import random

        return {
            "reply": random.choice(JOKES),
            "intent": "joke",
            "source": "offline",
        }

    def _identity(self, low: str) -> dict[str, Any] | None:
        if not re.search(
            r"\b(siapa kamu|kamu siapa|siapa dirimu|nama kamu|apa itu jarvis|kamu manusia|kamu robot|kamu ai)\b",
            low,
        ):
            return None
        return {
            "reply": (
                f"Saya {self.assistant_name()}, asisten pribadi yang berjalan lokal di perangkat Anda. "
                "Saya bisa mengobrol, mengingatkan, memantau sistem, melihat lewat kamera, "
                "dan mengendalikan perangkat rumah jika sudah dihubungkan."
            ),
            "intent": "identity",
            "source": "offline",
            "actions": [{"type": "ui", "tab": "hud"}],
        }

    def _capabilities(self, low: str) -> dict[str, Any] | None:
        if not re.search(
            r"\b(apa yang bisa|bisa apa|kemampuan|fitur|bantuan|help|perintah|command|cara pakai)\b",
            low,
        ):
            return None
        return {
            "reply": (
                "Saya bisa membantu dengan: jam dan tanggal, hitung matematika, catatan, "
                "pengingat, memori nama Anda, status sistem, cuaca, kamera dan analisis gambar, "
                "serta menyalakan atau mematikan perangkat rumah. Contoh: 'ingatkan saya 10 menit lagi minum', "
                "'nyalakan lampu ruang tamu', 'berapa 12 kali 8', atau 'lihat sekitar'."
            ),
            "intent": "capabilities",
            "source": "offline",
            "actions": [{"type": "ui", "tab": "hud"}],
        }

    # ------------------------------------------------------------------ time
    def _time(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(jam berapa|pukul berapa|tanggal berapa|hari apa|sekarang jam|what time|tanggal hari ini)\b", low):
            return None
        now = self.now()
        return {
            "reply": f"Sekarang pukul {self._time_text(now)} WIB, {self._date_text(now)}.",
            "intent": "time",
            "source": "offline",
            "actions": [{"type": "clock"}],
        }

    # ------------------------------------------------------------------ math
    def _math(self, low: str) -> dict[str, Any] | None:
        if (
            not re.search(
                r"\b(berapa|hitung|hasil|kalkulator|calculate|what is|akar|sqrt|pangkat|dikali|dibagi|ditambah|dikurangi)\b",
                low,
            )
            and not re.search(r"\d\s*[\+\-\*/x×÷%^]\s*\d", low)
        ):
            return None
        expression = self._extract_math(low)
        if not expression:
            return None
        try:
            tree = ast.parse(expression, mode="eval")
            value = _safe_eval(tree)
        except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError):
            return {
                "reply": "Ekspresi matematikanya belum bisa saya baca. Coba tulis seperti: 12 * 8 atau akar 144.",
                "intent": "math_error",
                "source": "offline",
            }
        return {
            "reply": f"Hasilnya {format_number(value)}.",
            "intent": "math",
            "source": "offline",
            "data": {"expression": expression, "result": value},
        }

    def _extract_math(self, low: str) -> str | None:
        text = low
        percent = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*dari\s*(\d+(?:[.,]\d+)?)", text)
        if percent:
            a = percent.group(1).replace(",", ".")
            b = percent.group(2).replace(",", ".")
            return f"({a}/100)*{b}"
        text = re.sub(r"\b(berapa|hitung|hasil(?: dari)?|kalkulator|calculate|what is|adalah|itu|ya)\b", " ", text)
        text = text.replace("dikali", "*").replace("kali", "*").replace("x", "*").replace("×", "*")
        text = text.replace("dibagi", "/").replace("bagi", "/").replace("÷", "/")
        text = text.replace("ditambah", "+").replace("tambah", "+").replace("plus", "+")
        text = text.replace("dikurangi", "-").replace("kurang", "-").replace("minus", "-")
        text = text.replace("pangkat", "**").replace("^", "**")
        text = text.replace("koma", ".").replace(",", ".")
        text = re.sub(r"\bakar(?: dari)?\b", "sqrt", text)
        text = re.sub(r"\b(sqrt|akar)\s*(\d+(?:\.\d+)?)", r"sqrt(\2)", text)
        text = re.sub(r"[?=]", " ", text)
        text = re.sub(r"[^0-9+\-*/%^(). a-zA-Z]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            return None
        if not re.search(r"\d", text):
            return None
        if not re.search(r"[+\-*/%^]|sqrt|akar|sin|cos|tan|log|ln", text):
            return None
        if len(text) > 200:
            return None
        # Hanya izinkan token yang dikenal.
        allowed = re.fullmatch(r"[0-9+\-*/%^(). a-zA-Z]+", text)
        if not allowed:
            return None
        return text

    # -------------------------------------------------------------- reminders
    def _reminder(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(ingatkan|pengingat|alarm|remind|reminder)\b", low):
            return None
        if re.search(r"\b(hapus|batalkan|clear)\b", low):
            return self._remove_reminder(low)
        if re.search(r"\b(apa|daftar|lihat|tampilkan|status)\b", low) and not re.search(
            r"\b(dalam|setelah|jam|pukul|\d+)\b", low
        ):
            pending = [item for item in self.scheduler.list() if not item.get("fired")]
            if not pending:
                return {"reply": "Tidak ada pengingat aktif, Tuan.", "intent": "reminder_list", "source": "offline"}
            lines = [
                f"{index + 1}. {item.get('text')} — {self._format_due(item.get('due'))}"
                for index, item in enumerate(pending[:8])
            ]
            return {
                "reply": "Pengingat aktif: " + "; ".join(lines) + ".",
                "intent": "reminder_list",
                "source": "offline",
                "actions": [{"type": "reminders"}],
            }

        parsed = self._parse_reminder(low)
        if not parsed:
            return {
                "reply": (
                    "Kapan saya harus mengingatkan? Contoh: 'ingatkan saya 10 menit lagi untuk minum' "
                    "atau 'alarm jam 07:00 besok'."
                ),
                "intent": "reminder_help",
                "source": "offline",
            }
        due, message, repeat = parsed
        reminder = self.scheduler.add(message, due, repeat=repeat)
        return {
            "reply": (
                f"Baik, {self.user_name()}. Saya ingatkan {self._format_due(reminder.get('due'))} "
                f"untuk {message}."
            ),
            "intent": "reminder_add",
            "source": "offline",
            "data": {"reminder": reminder},
            "actions": [{"type": "reminders"}, {"type": "toast", "text": "Pengingat dibuat"}],
        }

    def _parse_reminder(self, low: str) -> tuple[datetime, str, str] | None:
        now = self.now()
        repeat = "daily" if re.search(r"\b(setiap hari|tiap hari|daily)\b", low) else "none"
        if re.search(r"\b(setiap minggu|tiap minggu|weekly)\b", low):
            repeat = "weekly"

        relative = re.search(
            r"(?:(?:dalam|setelah|in)\s+)?(\d+)\s*(detik|menit|jam|seconds?|secs?|minutes?|mins?|hours?|hrs?)\b",
            low,
        )
        if relative:
            amount = int(relative.group(1))
            unit = relative.group(2)
            if unit.startswith(("detik", "second", "sec")):
                delta = timedelta(seconds=amount)
            elif unit.startswith(("menit", "minute", "min")):
                delta = timedelta(minutes=amount)
            else:
                delta = timedelta(hours=amount)
            due = now + delta
            rest = low[relative.end() :]
            message = re.sub(
                r"^(?:\s*(?:lagi|untuk|buat|agar|supaya|to|for)\b)+",
                "",
                rest,
            ).strip(" ,.-")
            return due, message or "Pengingat", repeat

        absolute = re.search(r"(?:jam|pukul|at)?\s*(\d{1,2})[:.](\d{2})", low)
        if absolute:
            hour = int(absolute.group(1))
            minute = int(absolute.group(2))
            if hour > 23 or minute > 59:
                return None
            due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if re.search(r"\bbesok\b|\btomorrow\b", low):
                due += timedelta(days=1)
            elif due <= now:
                due += timedelta(days=1)
            rest = low[absolute.end() :]
            message = re.sub(
                r"^(?:\s*(?:besok|tomorrow|untuk|buat|agar|supaya|to|for)\b)+",
                "",
                rest,
            ).strip(" ,.-")
            return due, message or "Pengingat", repeat

        if re.search(r"\bbesok\b|\btomorrow\b", low):
            due = (now + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
            message = re.sub(r"\b(ingatkan|pengingat|alarm|saya|aku|besok|tomorrow|untuk|buat)\b", " ", low)
            return due, re.sub(r"\s+", " ", message).strip() or "Pengingat", repeat
        return None

    def _format_due(self, value: Any) -> str:
        try:
            from .scheduler import parse_due

            due = parse_due(str(value))
        except (ValueError, TypeError):
            return str(value)
        now = self.now()
        if due.date() == now.date():
            return f"pukul {due.strftime('%H:%M')}"
        if due.date() == (now + timedelta(days=1)).date():
            return f"besok pukul {due.strftime('%H:%M')}"
        return f"{due.strftime('%d/%m/%Y %H:%M')}"

    def _remove_reminder(self, low: str) -> dict[str, Any]:
        pending = [item for item in self.scheduler.list() if not item.get("fired")]
        if not pending:
            return {"reply": "Tidak ada pengingat yang bisa dihapus.", "intent": "reminder_remove", "source": "offline"}
        number = re.search(r"(?:nomor|ke-?)?\s*(\d+)\b", low)
        if number:
            index = int(number.group(1)) - 1
            if 0 <= index < len(pending):
                self.scheduler.remove(pending[index]["id"])
                return {
                    "reply": f"Pengingat '{pending[index].get('text')}' dihapus.",
                    "intent": "reminder_remove",
                    "source": "offline",
                    "actions": [{"type": "reminders"}],
                }
        self.scheduler.remove(pending[0]["id"])
        return {
            "reply": f"Pengingat '{pending[0].get('text')}' dihapus.",
            "intent": "reminder_remove",
            "source": "offline",
            "actions": [{"type": "reminders"}],
        }

    # ------------------------------------------------------------------ notes
    def _notes(self, low: str) -> dict[str, Any] | None:
        if re.search(r"\b(hapus|delete)\b", low) and "catat" in low:
            match = re.search(r"(\d+)", low)
            items = self.notes.read() if isinstance(self.notes.read(), list) else []
            if match and items:
                index = int(match.group(1)) - 1
                if 0 <= index < len(items):
                    removed = items.pop(index)
                    self.notes.write(items)
                    return {
                        "reply": f"Catatan '{removed.get('text')}' dihapus.",
                        "intent": "note_remove",
                        "source": "offline",
                        "actions": [{"type": "notes"}],
                    }
            return {"reply": "Sebutkan nomor catatan yang ingin dihapus.", "intent": "note_remove", "source": "offline"}

        if re.search(r"\b(apa|lihat|tampilkan|daftar|semua)\b", low) and "catat" in low:
            items = self.notes.read() if isinstance(self.notes.read(), list) else []
            if not items:
                return {"reply": "Belum ada catatan tersimpan.", "intent": "note_list", "source": "offline"}
            lines = [
                f"{index + 1}. {item.get('text')}"
                for index, item in enumerate(items[-10:])
            ]
            return {
                "reply": "Catatan Anda: " + "; ".join(lines) + ".",
                "intent": "note_list",
                "source": "offline",
                "actions": [{"type": "notes"}],
            }

        match = re.match(r"^(?:tolong\s+)?(?:catat|catatan|simpan catatan|note)\b[\s:,-]*(.+)$", low)
        if not match:
            return None
        text = match.group(1).strip(" .")
        if not text:
            return {"reply": "Apa yang ingin dicatat?", "intent": "note_help", "source": "offline"}
        note = {
            "id": uuid.uuid4().hex[:10],
            "text": text[:1000],
            "at": self.now().isoformat(),
        }
        def mutate(items):
            if not isinstance(items, list):
                items = []
            items.append(note)
            return items[-200:]

        self.notes.update(mutate)
        return {
            "reply": f"Tercatat: {text}.",
            "intent": "note_add",
            "source": "offline",
            "actions": [{"type": "notes"}],
        }

    # ----------------------------------------------------------------- memory
    def _memory(self, low: str) -> dict[str, Any] | None:
        match = re.search(r"\b(?:nama saya|panggil saya|my name is)\s+(?:adalah\s+)?([a-z0-9 .'-]{2,48})", low)
        if match:
            name = match.group(1).strip(" .'-").title()
            if name:
                self.config.update({"user_name": name})
                self._add_fact(f"Nama pengguna: {name}")
                return {
                    "reply": f"Baik, saya akan memanggil Anda {name}.",
                    "intent": "memory_name",
                    "source": "offline",
                    "actions": [{"type": "config"}],
                }

        if re.search(r"\b(siapa nama saya|nama saya siapa)\b", low):
            return {
                "reply": f"Anda adalah {self.user_name()}.",
                "intent": "memory_name_query",
                "source": "offline",
            }

        if re.search(r"\b(apa yang kamu ingat|memori|ingatanmu|what do you remember)\b", low):
            facts = self._facts()
            if not facts:
                return {"reply": "Belum ada hal khusus yang saya ingat.", "intent": "memory_list", "source": "offline"}
            return {
                "reply": "Yang saya ingat: " + "; ".join(facts[-10:]) + ".",
                "intent": "memory_list",
                "source": "offline",
            }

        match = re.match(r"^(?:tolong\s+)?(?:ingat|ingatlah|remember)\b(?:\s+bahwa)?[\s:,-]*(.+)$", low)
        if match and not re.search(r"\b(ingatkan|pengingat)\b", low):
            fact = match.group(1).strip(" .")
            if fact:
                self._add_fact(fact)
                return {
                    "reply": f"Baik, saya ingat: {fact}.",
                    "intent": "memory_add",
                    "source": "offline",
                }

        match = re.match(r"^(?:lupakan|lupa|forget)\b(?:\s+bahwa)?[\s:,-]*(.+)$", low)
        if match:
            fact = match.group(1).strip(" .")
            removed = self._remove_fact(fact)
            return {
                "reply": "Sudah saya lupakan." if removed else "Saya tidak menemukan memori itu.",
                "intent": "memory_remove",
                "source": "offline",
            }
        return None

    # -------------------------------------------------------------- smarthome
    def _smarthome(self, low: str) -> dict[str, Any] | None:
        if re.search(r"\b(status rumah|daftar perangkat|perangkat apa|device apa|rumah saya)\b", low):
            devices = self.smarthome.devices()
            if not devices:
                return {
                    "reply": "Belum ada perangkat terdaftar. Buka tab Rumah untuk menambahkan.",
                    "intent": "home_status",
                    "source": "offline",
                    "actions": [{"type": "ui", "tab": "home"}],
                }
            return {
                "reply": self.smarthome.summary(),
                "intent": "home_status",
                "source": "offline",
                "actions": [{"type": "devices"}],
            }

        on_match = re.search(r"\b(?:nyalakan|hidupkan|onkan|turn on|switch on)\b\s*(.*)$", low)
        off_match = re.search(r"\b(?:matikan|padamkan|offkan|turn off|switch off)\b\s*(.*)$", low)
        set_match = re.search(
            r"\b(?:atur|set|ubah|jadikan)\b\s*(.+?)\s*(?:ke|jadi|menjadi|pada)?\s*(\d{1,3})\s*(%|derajat|c)?\b",
            low,
        )

        if not (on_match or off_match or set_match):
            return None

        if set_match:
            target = set_match.group(1).strip()
            value = int(set_match.group(2))
            devices = self.smarthome.resolve(target)
            if not devices:
                return self._device_not_found(target)
            if devices[0].get("type") == "ac":
                results = self.smarthome.set_many(devices, temperature=value)
                return {
                    "reply": f"AC diatur ke {value}°C.",
                    "intent": "home_set",
                    "source": "offline",
                    "actions": [{"type": "devices"}],
                    "data": {"devices": results},
                }
            results = self.smarthome.set_many(devices, level=value, on=True)
            return {
                "reply": f"{devices[0].get('name')} diatur ke {value}%.",
                "intent": "home_set",
                "source": "offline",
                "actions": [{"type": "devices"}],
                "data": {"devices": results},
            }

        on = bool(on_match)
        target = (on_match or off_match).group(1).strip()
        if not target:
            return {
                "reply": "Perangkat mana yang ingin dinyalakan atau dimatikan?",
                "intent": "home_help",
                "source": "offline",
                "actions": [{"type": "ui", "tab": "home"}],
            }
        devices = self.smarthome.resolve(target)
        if not devices:
            return self._device_not_found(target)
        results = self.smarthome.set_many(devices, on=on)
        errors = [item for item in results if item.get("error")]
        if len(results) == 1:
            reply = self.smarthome.describe_device(results[0])
        else:
            names = ", ".join(str(item.get("name")) for item in results)
            reply = f"{len(results)} perangkat {'dinyalakan' if on else 'dimatikan'}: {names}."
        if errors:
            reply += " Sebagian gagal: " + "; ".join(str(item.get("error")) for item in errors[:2])
        return {
            "reply": reply,
            "intent": "home_on" if on else "home_off",
            "source": "offline",
            "actions": [{"type": "devices"}],
            "data": {"devices": results},
        }

    def _device_not_found(self, target: str) -> dict[str, Any]:
        devices = self.smarthome.devices()
        names = ", ".join(str(item.get("name")) for item in devices[:8]) or "belum ada"
        return {
            "reply": f"Saya tidak menemukan perangkat '{target}'. Yang tersedia: {names}.",
            "intent": "home_not_found",
            "source": "offline",
            "actions": [{"type": "ui", "tab": "home"}],
        }

    # ----------------------------------------------------------------- vision
    def _vision(self, low: str) -> dict[str, Any] | None:
        if re.search(r"\b(matikan|tutup|stop)\b.*\b(kamera|camera|vision)\b", low):
            return {
                "reply": "Kamera saya matikan.",
                "intent": "vision_stop",
                "source": "offline",
                "actions": [{"type": "camera", "action": "stop"}],
            }
        if re.search(r"\b(aktifkan|buka|nyalakan|start)\b.*\b(kamera|camera|vision)\b", low):
            return {
                "reply": "Kamera aktif. Saya siap melihat, Tuan.",
                "intent": "vision_start",
                "source": "offline",
                "actions": [{"type": "camera", "action": "start"}],
            }
        if re.search(r"\b(foto|snapshot|potret|capture)\b", low):
            return {
                "reply": "Saya mengambil gambar dari kamera.",
                "intent": "vision_snapshot",
                "source": "offline",
                "actions": [{"type": "camera", "action": "snapshot"}],
            }
        if re.search(
            r"\b(lihat sekitar|apa yang kamu lihat|apa yang terlihat|pindai|scan|analisis gambar|deskripsikan|lihat kamera)\b",
            low,
        ):
            return {
                "reply": "Saya sedang memindai pandangan kamera. Hasilnya akan muncul sebentar lagi.",
                "intent": "vision_analyze",
                "source": "offline",
                "actions": [{"type": "camera", "action": "analyze"}],
            }
        if re.search(r"\bkamera\b", low):
            return {
                "reply": "Membuka panel kamera.",
                "intent": "vision_open",
                "source": "offline",
                "actions": [{"type": "ui", "tab": "vision"}],
            }
        return None

    # ----------------------------------------------------------------- system
    def _system(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(status sistem|cpu|ram|memori|baterai|battery|penyimpanan|disk|suhu perangkat|suhu cpu|system)\b", low):
            return None
        snap = self.system.snapshot()
        cpu = snap.get("cpu", {})
        memory = snap.get("memory", {})
        disk = snap.get("disk", {})
        battery = snap.get("battery")
        parts = [
            f"CPU {cpu.get('percent')}% dari {cpu.get('cores')} inti",
            f"RAM {memory.get('percent')}% ({memory.get('used_human')} dari {memory.get('total_human')})",
            f"penyimpanan {disk.get('percent')}% ({disk.get('free_human')} tersisa)",
        ]
        if battery:
            parts.append(
                f"baterai {battery.get('percent')}%"
                + (" (mengisi daya)" if battery.get("charging") else "")
            )
        if snap.get("temperature") is not None:
            parts.append(f"suhu perangkat {snap.get('temperature')}°C")
        return {
            "reply": "Status sistem: " + ", ".join(parts) + ".",
            "intent": "system",
            "source": "offline",
            "actions": [{"type": "system"}],
            "data": snap,
        }

    # ---------------------------------------------------------------- weather
    def _weather(self, low: str) -> dict[str, Any] | None:
        if not re.search(r"\b(cuaca|prakiraan|hujan|suhu di|temperature|weather)\b", low):
            return None
        data = self.weather.current()
        return {
            "reply": self.weather.summary(data),
            "intent": "weather",
            "source": "offline",
            "actions": [{"type": "weather"}],
            "data": data,
        }

    # ------------------------------------------------------------- AI bridge
    def _ai_or_fallback(self, text: str) -> dict[str, Any]:
        status = self.ai.status(probe=True)
        if status.get("active") != "offline":
            messages = []
            max_history = int(self.config.get("ai.max_history", 10))
            for item in self.history_items(limit=max_history):
                role = "assistant" if item.get("role") == "assistant" else "user"
                content = str(item.get("text", "")).strip()
                if content:
                    messages.append({"role": role, "content": content})
            if not messages or messages[-1].get("content") != text:
                messages.append({"role": "user", "content": text})
            prompt = self.ai.build_system_prompt(
                self.user_name(),
                self._facts(),
                self.smarthome.summary(),
                str(self.config.get("timezone", "Asia/Jakarta")),
            )
            result = self.ai.chat(messages, system_prompt=prompt)
            if result.get("ok"):
                return {
                    "reply": result.get("text", ""),
                    "intent": "ai_chat",
                    "source": result.get("provider", "ai"),
                    "data": {"model": result.get("model")},
                }
            error = result.get("error") or "Model AI tidak merespons"
            return {
                "reply": (
                    "Model AI sedang tidak bisa dihubungi, jadi saya beralih ke mode luring. "
                    f"Teknis: {error[:160]}. Saya tetap bisa menjalankan perintah dasar seperti jam, "
                    "hitung, catatan, pengingat, sistem, cuaca, kamera, dan perangkat rumah."
                ),
                "intent": "ai_error",
                "source": "offline",
                "data": {"error": error},
            }

        if self.config.get("ai.mode") == "offline":
            return {
                "reply": (
                    "Mode luring aktif. Saya bisa membantu dengan jam, hitung, catatan, pengingat, "
                    "status sistem, cuaca, kamera, dan perangkat rumah. Coba: 'berapa 12 kali 8' "
                    "atau 'ingatkan saya 10 menit lagi minum'."
                ),
                "intent": "offline_fallback",
                "source": "offline",
            }

        return {
            "reply": (
                "Saya belum menemukan perintah yang cocok, dan belum ada model AI lokal yang aktif. "
                "Anda bisa mengaktifkan Ollama di Pengaturan, atau mencoba perintah seperti "
                "'jam berapa', 'catat beli susu', 'nyalakan lampu', atau 'lihat sekitar'."
            ),
            "intent": "offline_fallback",
            "source": "offline",
        }
