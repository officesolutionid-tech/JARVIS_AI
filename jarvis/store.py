"""Penyimpanan JSON lokal yang aman untuk penulisan bersamaan."""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable


def atomic_write_json(path: Path, data: Any) -> None:
    """Tulis JSON secara atomik: file sementara lalu ``os.replace``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(
        f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}"
    )
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def read_json(path: Path, default: Any) -> Any:
    """Baca JSON; kembalikan salinan ``default`` bila file rusak/tidak ada."""
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, TypeError):
        return copy.deepcopy(default)


class JsonStore:
    """Satu berkas JSON dengan kunci baca/tulis dan penulisan atomik."""

    def __init__(self, path: Path | str, default: Any):
        self.path = Path(path)
        self._default = default
        self._lock = threading.RLock()
        self._data = read_json(self.path, default)
        if not isinstance(self._data, type(default)):
            self._data = copy.deepcopy(default)

    def read(self) -> Any:
        with self._lock:
            return copy.deepcopy(self._data)

    def write(self, data: Any) -> Any:
        with self._lock:
            if not isinstance(data, type(self._default)):
                raise TypeError(
                    f"{self.path.name}: tipe data harus "
                    f"{type(self._default).__name__}"
                )
            self._data = copy.deepcopy(data)
            atomic_write_json(self.path, self._data)
            return copy.deepcopy(self._data)

    def update(self, mutator: Callable[[Any], Any]) -> Any:
        """Ubah data di dalam kunci, lalu simpan. Mutator boleh mengembalikan
        ``None`` bila mengubah objek di tempat."""
        with self._lock:
            working = copy.deepcopy(self._data)
            result = mutator(working)
            if result is not None:
                working = result
            self.write(working)
            return copy.deepcopy(self._data)

    def reset(self) -> Any:
        return self.write(copy.deepcopy(self._default))
