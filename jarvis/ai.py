"""Mesin AI hybrid: Ollama lokal, endpoint OpenAI-compatible, atau luring."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

VISION_HINTS = ("llava", "vision", "qwen2.5vl", "qwen2.5-vl", "minicpm-v", "moondream", "bakllava")
MODEL_PRIORITY = ("qwen", "llama", "mistral", "gemma", "phi", "deepseek", "granite")


def _short_error(exc: Exception) -> str:
    text = str(exc).strip().replace("\n", " ")
    return text[:240] if text else exc.__class__.__name__


class AIEngine:
    def __init__(self, config):
        self.config = config
        self._lock = threading.RLock()
        self._status: dict[str, Any] | None = None
        self._status_at = 0.0

    # ------------------------------------------------------------------ HTTP
    @staticmethod
    def _request_json(
        url: str,
        payload: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 10.0,
        method: str | None = None,
    ) -> Any:
        body = None
        request_headers = {"User-Agent": "JARVIS-AI/1.0", "Accept": "application/json"}
        if headers:
            request_headers.update(headers)
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            url, data=body, headers=request_headers, method=method
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    def _ollama_models(self) -> tuple[bool, list[str], str | None]:
        base = str(self.config.get("ai.ollama_url", "")).rstrip("/")
        if not base:
            return False, [], "URL Ollama kosong"
        try:
            data = self._request_json(base + "/api/tags", timeout=2.5)
            models = []
            for item in data.get("models", []) if isinstance(data, dict) else []:
                name = item.get("name") or item.get("model")
                if name:
                    models.append(str(name))
            return True, models, None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return False, [], _short_error(exc)

    def _openai_configured(self) -> bool:
        return bool(
            self.config.get("ai.openai_key")
            and self.config.get("ai.openai_base")
            and self.config.get("ai.openai_model")
        )

    def _pick_model(self, models: list[str]) -> str | None:
        if not models:
            return None
        configured = str(self.config.get("ai.ollama_model", "")).strip()
        if configured:
            for model in models:
                if model == configured or model.split(":")[0] == configured:
                    return model
        for hint in MODEL_PRIORITY:
            for model in models:
                if hint in model.lower() and not any(v in model.lower() for v in VISION_HINTS):
                    return model
        for model in models:
            if not any(v in model.lower() for v in VISION_HINTS):
                return model
        return models[0]

    # ---------------------------------------------------------------- status
    def status(self, force: bool = False, probe: bool = True) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            if not force and self._status and now - self._status_at < 15:
                return dict(self._status)
        mode = str(self.config.get("ai.mode", "auto"))
        if mode == "offline" or not probe:
            status = {
                "mode": mode,
                "active": "offline",
                "ollama": {"available": False, "url": self.config.get("ai.ollama_url"), "models": [], "error": None},
                "openai": {
                    "configured": self._openai_configured(),
                    "base": self.config.get("ai.openai_base"),
                    "model": self.config.get("ai.openai_model"),
                },
                "vision": {"available": False, "model": None},
                "checked_at": now,
            }
            with self._lock:
                self._status = status
                self._status_at = now
            return dict(status)

        available, models, error = self._ollama_models()
        chosen = self._pick_model(models) if available else None
        vision_models = [m for m in models if any(h in m.lower() for h in VISION_HINTS)]
        configured_vision = str(self.config.get("ai.ollama_vision_model", "")).strip()
        vision_model = None
        if configured_vision:
            vision_model = configured_vision
        elif vision_models:
            vision_model = vision_models[0]
        elif self._openai_configured():
            vision_model = self.config.get("ai.openai_model")

        openai_ok = self._openai_configured()
        if mode == "ollama":
            active = "ollama" if available and chosen else "offline"
        elif mode == "openai":
            active = "openai" if openai_ok else "offline"
        else:
            if available and chosen:
                active = "ollama"
            elif openai_ok:
                active = "openai"
            else:
                active = "offline"

        status = {
            "mode": mode,
            "active": active,
            "ollama": {
                "available": available,
                "url": self.config.get("ai.ollama_url"),
                "models": models,
                "model": chosen,
                "error": error,
            },
            "openai": {
                "configured": openai_ok,
                "base": self.config.get("ai.openai_base"),
                "model": self.config.get("ai.openai_model"),
            },
            "vision": {"available": bool(vision_model), "model": vision_model},
            "checked_at": now,
        }
        with self._lock:
            self._status = status
            self._status_at = now
        return dict(status)

    # ------------------------------------------------------------------ chat
    def chat(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        status = self.status(probe=True)
        active = status.get("active")
        if active == "offline":
            return {
                "ok": False,
                "text": "",
                "provider": "offline",
                "error": "Tidak ada model AI aktif. JARVIS memakai otak perintah luring.",
            }

        timeout = float(self.config.get("ai.timeout", 60))
        temperature = float(self.config.get("ai.temperature", 0.7))
        prepared: list[dict[str, str]] = []
        if system_prompt:
            prepared.append({"role": "system", "content": system_prompt})
        prepared.extend(messages)

        if active == "ollama":
            model = status.get("ollama", {}).get("model")
            if not model:
                return {"ok": False, "text": "", "provider": "ollama", "error": "Model Ollama belum dipilih."}
            base = str(self.config.get("ai.ollama_url", "")).rstrip("/")
            try:
                data = self._request_json(
                    base + "/api/chat",
                    {
                        "model": model,
                        "messages": prepared,
                        "stream": False,
                        "options": {"temperature": temperature, "num_predict": 700},
                    },
                    timeout=timeout,
                )
                text = ""
                if isinstance(data, dict):
                    message = data.get("message") or {}
                    text = str(message.get("content") or data.get("response") or "").strip()
                if not text:
                    raise ValueError("Ollama mengembalikan jawaban kosong")
                return {"ok": True, "text": text, "provider": "ollama", "model": model, "error": None}
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                return {
                    "ok": False,
                    "text": "",
                    "provider": "ollama",
                    "model": model,
                    "error": _short_error(exc),
                }

        if active == "openai":
            base = str(self.config.get("ai.openai_base", "")).rstrip("/")
            key = str(self.config.get("ai.openai_key", ""))
            model = str(self.config.get("ai.openai_model", ""))
            try:
                data = self._request_json(
                    base + "/chat/completions",
                    {
                        "model": model,
                        "messages": prepared,
                        "temperature": temperature,
                        "max_tokens": 700,
                    },
                    headers={"Authorization": f"Bearer {key}"},
                    timeout=timeout,
                )
                choices = data.get("choices") if isinstance(data, dict) else None
                text = ""
                if choices:
                    text = str((choices[0].get("message") or {}).get("content") or "").strip()
                if not text:
                    raise ValueError("Endpoint AI mengembalikan jawaban kosong")
                return {"ok": True, "text": text, "provider": "openai", "model": model, "error": None}
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
                return {
                    "ok": False,
                    "text": "",
                    "provider": "openai",
                    "model": model,
                    "error": _short_error(exc),
                }

        return {"ok": False, "text": "", "provider": "offline", "error": "Mode AI tidak dikenali."}

    # --------------------------------------------------------------- vision
    def describe_image(self, base64_image: str, prompt: str) -> dict[str, Any]:
        status = self.status(probe=True)
        vision = status.get("vision") or {}
        if not vision.get("available"):
            return {
                "ok": False,
                "text": "",
                "error": "Belum ada model visual. Pasang misalnya llava atau qwen2.5vl di Ollama.",
            }
        model = vision.get("model")
        timeout = float(self.config.get("ai.timeout", 60))

        if status.get("active") == "ollama" or str(model) in (status.get("ollama", {}).get("models") or []):
            base = str(self.config.get("ai.ollama_url", "")).rstrip("/")
            try:
                data = self._request_json(
                    base + "/api/generate",
                    {
                        "model": model,
                        "prompt": prompt,
                        "images": [base64_image],
                        "stream": False,
                        "options": {"temperature": 0.2, "num_predict": 350},
                    },
                    timeout=timeout,
                )
                text = str(data.get("response", "")).strip() if isinstance(data, dict) else ""
                if not text:
                    raise ValueError("Model visual mengembalikan jawaban kosong")
                return {"ok": True, "text": text, "provider": "ollama", "model": model, "error": None}
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                return {"ok": False, "text": "", "provider": "ollama", "model": model, "error": _short_error(exc)}

        if status.get("openai", {}).get("configured"):
            base = str(self.config.get("ai.openai_base", "")).rstrip("/")
            key = str(self.config.get("ai.openai_key", ""))
            model = str(self.config.get("ai.openai_model", ""))
            try:
                data = self._request_json(
                    base + "/chat/completions",
                    {
                        "model": model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
                                    },
                                ],
                            }
                        ],
                        "max_tokens": 350,
                    },
                    headers={"Authorization": f"Bearer {key}"},
                    timeout=timeout,
                )
                choices = data.get("choices") if isinstance(data, dict) else None
                text = ""
                if choices:
                    text = str((choices[0].get("message") or {}).get("content") or "").strip()
                if not text:
                    raise ValueError("Model visual mengembalikan jawaban kosong")
                return {"ok": True, "text": text, "provider": "openai", "model": model, "error": None}
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
                return {"ok": False, "text": "", "provider": "openai", "model": model, "error": _short_error(exc)}

        return {"ok": False, "text": "", "error": "Model visual tidak tersedia."}

    # ---------------------------------------------------------------- prompt
    def build_system_prompt(
        self,
        user_name: str,
        facts: list[str],
        devices_summary: str = "",
        timezone: str = "Asia/Jakarta",
    ) -> str:
        now = datetime.now()
        try:
            from zoneinfo import ZoneInfo

            now = datetime.now(ZoneInfo(timezone))
        except Exception:
            pass
        lines = [
            "Kamu adalah JARVIS, asisten AI pribadi berbahasa Indonesia yang tenang, cerdas, dan efisien.",
            f"Panggil pengguna dengan sebutan '{user_name}'. Jawab ringkas (maksimal 120 kata) kecuali diminta detail.",
            f"Waktu lokal saat ini: {now.strftime('%A, %d %B %Y pukul %H:%M')} ({timezone}).",
            "Kamu berjalan lokal di perangkat pengguna. Jangan mengaku memiliki akses internet, kamera, atau perangkat rumah",
            "kecuali konteks di bawah menyebutkannya. Perintah perangkat dan pengingat ditangani oleh router lokal JARVIS.",
            "Jangan pernah mengarang data sistem, cuaca, atau status perangkat.",
            "Gunakan bahasa Indonesia yang natural. Hindari format markdown yang rumit; jawab seperti asisten suara.",
        ]
        if facts:
            lines.append("Hal yang diingat tentang pengguna: " + "; ".join(facts[:12]) + ".")
        if devices_summary:
            lines.append("Status rumah saat ini: " + devices_summary)
        return "\n".join(lines)

    def test(self) -> dict[str, Any]:
        result = self.chat(
            [{"role": "user", "content": "Balas dengan satu kata: siap"}],
            system_prompt="Kamu adalah asisten yang menjawab sangat singkat.",
        )
        if result.get("ok"):
            result["message"] = f"Terhubung ke {result.get('provider')} ({result.get('model')})."
        else:
            result["message"] = result.get("error") or "Koneksi AI gagal."
        return result
