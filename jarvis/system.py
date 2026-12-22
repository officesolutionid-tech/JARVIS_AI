"""Pemantauan sistem tanpa dependensi pihak ketiga."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _bytes_to_human(value: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    number = float(value)
    for unit in units:
        if abs(number) < 1024 or unit == units[-1]:
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} TB"


class SystemMonitor:
    """Ambil CPU, RAM, disk, baterai, suhu, dan jaringan dari sistem."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._last_cpu: tuple[int, int] | None = None
        self._last_net: tuple[float, int, int] | None = None
        self._boot = time.time() - self._uptime_seconds()

    # ------------------------------------------------------------------ CPU
    def _cpu_times(self) -> tuple[int, int] | None:
        line = ""
        for row in _read_text("/proc/stat").splitlines():
            if row.startswith("cpu "):
                line = row
                break
        if not line:
            return None
        parts = line.split()
        try:
            values = [int(part) for part in parts[1:]]
        except ValueError:
            return None
        if len(values) < 4:
            return None
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        total = sum(values)
        return idle, total

    def _cpu_percent(self) -> float:
        current = self._cpu_times()
        if current is None:
            load = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
            cores = os.cpu_count() or 1
            return round(min(100.0, max(0.0, load / cores * 100.0)), 1)
        with self._lock:
            previous = self._last_cpu
            self._last_cpu = current
        if previous is None:
            return 0.0
        idle_delta = current[0] - previous[0]
        total_delta = current[1] - previous[1]
        if total_delta <= 0:
            return 0.0
        return round(max(0.0, min(100.0, (1.0 - idle_delta / total_delta) * 100.0)), 1)

    # --------------------------------------------------------------- memory
    def _memory(self) -> dict[str, Any]:
        info: dict[str, int] = {}
        for row in _read_text("/proc/meminfo").splitlines():
            key, _, rest = row.partition(":")
            parts = rest.strip().split()
            if parts and parts[0].isdigit():
                info[key] = int(parts[0]) * 1024
        total = info.get("MemTotal", 0)
        available = info.get("MemAvailable")
        if available is None:
            available = info.get("MemFree", 0) + info.get("Buffers", 0) + info.get("Cached", 0)
        used = max(0, total - available)
        if not total:
            try:
                page = os.sysconf("SC_PAGE_SIZE")
                total = os.sysconf("SC_PHYS_PAGES") * page
                used = 0
                available = total
            except (ValueError, OSError):
                total = used = available = 0
        percent = round(used / total * 100, 1) if total else 0.0
        return {
            "total": total,
            "used": used,
            "available": available,
            "percent": percent,
            "total_human": _bytes_to_human(total),
            "used_human": _bytes_to_human(used),
            "available_human": _bytes_to_human(available),
        }

    # ----------------------------------------------------------------- disk
    def _disk(self) -> dict[str, Any]:
        target = Path(__file__).resolve().parent.parent
        try:
            usage = shutil.disk_usage(str(target))
        except OSError:
            return {"total": 0, "used": 0, "free": 0, "percent": 0.0}
        percent = round(usage.used / usage.total * 100, 1) if usage.total else 0.0
        return {
            "total": usage.total,
            "used": usage.used,
            "free": usage.free,
            "percent": percent,
            "total_human": _bytes_to_human(usage.total),
            "used_human": _bytes_to_human(usage.used),
            "free_human": _bytes_to_human(usage.free),
        }

    # -------------------------------------------------------------- battery
    def _battery(self) -> dict[str, Any] | None:
        if shutil.which("termux-battery-status"):
            try:
                proc = subprocess.run(
                    ["termux-battery-status"],
                    capture_output=True,
                    text=True,
                    timeout=2.5,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    data = json.loads(proc.stdout)
                    percent = data.get("percentage")
                    if isinstance(percent, (int, float)):
                        status = str(data.get("status", "")).upper()
                        return {
                            "percent": round(float(percent), 1),
                            "charging": status in {"CHARGING", "FULL"},
                            "status": status or "UNKNOWN",
                            "temperature": data.get("temperature"),
                            "source": "termux",
                        }
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass

        for base in sorted(Path("/sys/class/power_supply").glob("BAT*")):
            capacity = _read_text(str(base / "capacity")).strip()
            status = _read_text(str(base / "status")).strip()
            if capacity.isdigit():
                temp_raw = _read_text(str(base / "temp")).strip()
                temp = None
                if temp_raw.lstrip("-").isdigit():
                    temp = round(int(temp_raw) / 10.0, 1)
                return {
                    "percent": float(capacity),
                    "charging": status.lower() in {"charging", "full"},
                    "status": status.upper() or "UNKNOWN",
                    "temperature": temp,
                    "source": "sysfs",
                }
        return None

    # ----------------------------------------------------------- temperature
    def _temperature(self) -> float | None:
        values: list[float] = []
        for zone in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
            raw = _read_text(str(zone)).strip()
            if not raw.lstrip("-").isdigit():
                continue
            value = float(raw)
            if value > 1000:
                value /= 1000.0
            if -20 <= value <= 150:
                values.append(value)
        return round(max(values), 1) if values else None

    # --------------------------------------------------------------- network
    def _network(self) -> dict[str, Any]:
        rx = tx = 0
        for row in _read_text("/proc/net/dev").splitlines()[2:]:
            if ":" not in row:
                continue
            name, data = row.split(":", 1)
            if name.strip() == "lo":
                continue
            parts = data.split()
            if len(parts) >= 9:
                try:
                    rx += int(parts[0])
                    tx += int(parts[8])
                except ValueError:
                    continue
        now = time.time()
        with self._lock:
            previous = self._last_net
            self._last_net = (now, rx, tx)
        rx_rate = tx_rate = 0.0
        if previous:
            elapsed = max(0.001, now - previous[0])
            rx_rate = max(0.0, (rx - previous[1]) / elapsed)
            tx_rate = max(0.0, (tx - previous[2]) / elapsed)
        return {
            "rx": rx,
            "tx": tx,
            "rx_rate": round(rx_rate, 1),
            "tx_rate": round(tx_rate, 1),
            "rx_rate_human": f"{_bytes_to_human(rx_rate)}/s",
            "tx_rate_human": f"{_bytes_to_human(tx_rate)}/s",
        }

    def _uptime_seconds(self) -> float:
        raw = _read_text("/proc/uptime").strip().split()
        try:
            return float(raw[0])
        except (IndexError, ValueError):
            return max(0.0, time.time() - self._boot)

    def snapshot(self) -> dict[str, Any]:
        load: list[float] = []
        try:
            load = [round(value, 2) for value in os.getloadavg()]
        except (OSError, AttributeError):
            pass
        uptime = self._uptime_seconds()
        return {
            "ok": True,
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "timestamp": time.time(),
            "host": {
                "name": platform.node() or "perangkat",
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "python": platform.python_version(),
            },
            "cpu": {
                "percent": self._cpu_percent(),
                "cores": os.cpu_count() or 1,
                "load": load,
            },
            "memory": self._memory(),
            "disk": self._disk(),
            "battery": self._battery(),
            "temperature": self._temperature(),
            "uptime": round(uptime, 1),
            "uptime_human": self._human_duration(uptime),
            "network": self._network(),
        }

    @staticmethod
    def _human_duration(seconds: float) -> str:
        seconds = int(max(0, seconds))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, _ = divmod(rem, 60)
        if days:
            return f"{days} hari {hours} jam"
        if hours:
            return f"{hours} jam {minutes} menit"
        return f"{minutes} menit"
