"""Disk-backed cache for OM API responses.

Sandbox is shared and slow; aggressive caching with a 1-hour TTL absorbs
most of the latency and avoids rate-limit warnings during demo recording.
Keys are deterministic over (path, sorted query params).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import diskcache

from .config import get_settings


_settings = get_settings()
_CACHE_DIR = Path(_settings.cache_dir)
_CACHE_DIR.mkdir(parents=True, exist_ok=True)
_cache = diskcache.Cache(str(_CACHE_DIR))


def make_key(path: str, params: dict[str, Any] | None = None) -> str:
    payload = {"path": path, "params": params or {}}
    raw = json.dumps(payload, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:32]


def get(path: str, params: dict[str, Any] | None = None) -> Any | None:
    return _cache.get(make_key(path, params))


def set(path: str, params: dict[str, Any] | None, value: Any, ttl: int | None = None) -> None:
    _cache.set(make_key(path, params), value, expire=ttl or _settings.cache_ttl_seconds)


def clear() -> None:
    _cache.clear()


def stats() -> dict[str, int]:
    return {"size": len(_cache), "volume_bytes": int(_cache.volume())}
