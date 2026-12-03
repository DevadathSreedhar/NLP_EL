"""Disk + in-memory LRU cache keyed by canonical pipeline config hash."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
from threading import RLock
from typing import Any

import diskcache
import orjson


class ConfigCache:
    """Two-tier cache (in-memory LRU + persistent diskcache) keyed by config_hash."""

    def __init__(self, cache_dir: Path, max_mem_items: int = 32) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._disk = diskcache.Cache(str(self.cache_dir / "diskcache"))
        self._mem: OrderedDict[str, Any] = OrderedDict()
        self._max_mem = max_mem_items
        self._lock = RLock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            if key in self._mem:
                self._mem.move_to_end(key)
                return self._mem[key]
        raw = self._disk.get(key)
        if raw is None:
            return None
        val = orjson.loads(raw) if isinstance(raw, (bytes, bytearray)) else raw
        self._put_mem(key, val)
        return val

    def set(self, key: str, value: Any, serialize_json: bool = True) -> None:
        self._put_mem(key, value)
        if serialize_json:
            self._disk.set(key, orjson.dumps(value))
        else:
            self._disk.set(key, value)

    def _put_mem(self, key: str, value: Any) -> None:
        with self._lock:
            self._mem[key] = value
            self._mem.move_to_end(key)
            while len(self._mem) > self._max_mem:
                self._mem.popitem(last=False)

    def close(self) -> None:
        self._disk.close()
