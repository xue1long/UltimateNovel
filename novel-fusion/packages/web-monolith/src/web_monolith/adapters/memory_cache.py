"""V2.2 task 2 — TTL + LRU cache in front of :class:`PersistentMemoryAdapter`.

Wraps the on-disk L2 adapter so repeated reads of the same project or
chapter stay in-process.  Cache entries are evicted on explicit writes
(via :meth:`invalidate`) and on TTL expiry so the read path can never
serve a stale snapshot beyond the configured TTL.

ADR-0022 §6.1 acceptance budget is the headline number:
``10_000_chapter_fixture < 60s``.  Without caching every ``get_chapter``
incurs an ``open()`` + ``json.load()`` + ``RLock`` roundtrip; with a
warm cache (target hit ratio > 80% per ADR-0022 §6.1) the read path is
a pure dict lookup.

Design choices
--------------
* **Backend** — :class:`lru_dict.LRUDict` (C-implemented LRU).  We do
  not require the dep at import time; if ``lru-dict`` is missing we
  fall back to a small pure-Python OrderedDict-based LRU so the cache
  still functions (just slower).
* **TTL** — 60s default, configurable via the ``L2_CACHE_TTL_S`` env
  var so ops can tune for their load profile without re-deploying.
* **Cache key prefix** — ``mem:proj:{id}`` and ``mem:chap:{pid}:{cid}``
  (matches the ADR-0022 §6.1 contract; the prefix is the discriminator
  if the cache is ever swapped for a Redis-backed shared cache).
* **Thread-safety** — guarded by an :class:`threading.RLock`; the
  underlying persistent adapter also has per-project RLocks so the
  two locks are non-overlapping (cache lock for the in-process dict;
  adapter lock for the on-disk state.json write).
* **Disk-spy integration** — :meth:`get_project` /
  :meth:`get_chapter` use ``Path.open()`` only on cache miss; tests
  verify the cache HIT path does NOT call ``open()`` (see
  ``tests/test_memory_cache.py::test_cache_hit_avoids_disk_io``).
"""
from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _ttl_from_env() -> float:
    """Read ``L2_CACHE_TTL_S`` from the environment (default 60s)."""
    raw = os.environ.get("L2_CACHE_TTL_S", "60")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 60.0


def _max_entries_from_env() -> int:
    """Read ``L2_CACHE_MAX_ENTRIES`` from the environment (default 1024)."""
    raw = os.environ.get("L2_CACHE_MAX_ENTRIES", "1024")
    try:
        return max(1, int(raw))
    except ValueError:
        return 1024


# Cache-key prefixes (ADR-0022 §6.1 contract).
_PROJ_PREFIX = "mem:proj:"
_CHAP_PREFIX = "mem:chap:"


@dataclass
class _Entry:
    """One cache entry: the stored value + the monotonic expiry deadline."""
    value: Any
    expires_at: float


class _LRU:
    """Minimal pure-Python LRU.  Used only as a fallback when ``lru-dict``
    is not importable; tests targeting the bench suite install the real
    package for accurate numbers.

    Public surface matches what we use: ``__setitem__``,
    ``__getitem__`` (raises :class:`KeyError` on miss), ``__delitem__``,
    ``__contains__``, ``__len__``, ``pop`` and ``clear``.
    """

    def __init__(self, capacity: int) -> None:
        self._capacity = max(1, int(capacity))
        self._data: "OrderedDict[str, _Entry]" = OrderedDict()

    def __setitem__(self, key: str, value: _Entry) -> None:
        if key in self._data:
            self._data.move_to_end(key)
        self._data[key] = value
        while len(self._data) > self._capacity:
            self._data.popitem(last=False)

    def __getitem__(self, key: str) -> _Entry:
        entry = self._data[key]  # may raise KeyError
        self._data.move_to_end(key)
        return entry

    def __delitem__(self, key: str) -> None:
        del self._data[key]

    def __contains__(self, key: str) -> bool:
        return key in self._data

    def __len__(self) -> int:
        return len(self._data)

    def pop(self, key: str, default: Any = None) -> Any:
        return self._data.pop(key, default)

    def clear(self) -> None:
        self._data.clear()


def _make_lru(capacity: int) -> Any:
    """Build an LRU — prefer the C implementation, fall back to pure-Python."""
    try:
        from lru_dict import LRUDict  # type: ignore[import-not-found]
        # LRUDict exposes __setitem__/__getitem__/__delitem__/__contains__/
        # __len__/clear which is the surface we need; we store _Entry as
        # the value (the wrapper logic stays identical).
        return LRUDict(capacity)
    except Exception:
        return _LRU(capacity)


class MemoryCache:
    """TTL + LRU cache wrapper around :class:`PersistentMemoryAdapter`.

    The wrapper implements only the read + invalidate API — write paths
    (``create_project``, ``upsert_chapter``) are intentionally delegated
    to the underlying adapter so the on-disk state.json is the only
    source of truth for mutation; the cache simply forgets the stale
    entry after the write returns.

    Example::

        adapter = PersistentMemoryAdapter()
        cache = MemoryCache(adapter)
        adapter.upsert_chapter("proj-1", {"chapter_id": "ch-1", ...})
        cache.invalidate("proj-1", "ch-1")  # bust the cache post-write
        cached = cache.get_chapter("proj-1", "ch-1")  # miss -> disk -> cache
        cached2 = cache.get_chapter("proj-1", "ch-1")  # HIT (no disk I/O)

    Stats
    -----
    :attr:`hits` and :attr:`misses` increment on every read so the
    bench suite can compute the hit ratio live (target > 80% per
    ADR-0022 §6.1).
    """

    def __init__(
        self,
        adapter: Any,
        *,
        ttl_s: float | None = None,
        max_entries: int | None = None,
    ) -> None:
        self._adapter = adapter
        self._ttl = ttl_s if ttl_s is not None else _ttl_from_env()
        self._max = max_entries if max_entries is not None else _max_entries_from_env()
        self._lock = threading.RLock()
        # ``self._lru`` is either an LRUDict (C) or the pure-Python _LRU;
        # both expose __getitem__/__setitem__/pop/clear.  Tests can
        # monkey-patch either to assert eviction ordering.
        self._lru: Any = _make_lru(self._max)
        self.hits = 0
        self.misses = 0
        self.expirations = 0

    # ------------------------------------------------------------------
    # Read API (cached)
    # ------------------------------------------------------------------

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Return the cached project, falling through to ``adapter`` on miss."""
        key = _PROJ_PREFIX + project_id
        with self._lock:
            entry = self._lru_get(key)
            if entry is not None:
                self.hits += 1
                return dict(entry.value) if entry.value else None
            self.misses += 1
        # miss — read from disk OUTSIDE the cache lock so the on-disk
        # RLock isn't held while we re-populate the cache.
        value = self._adapter.get_project(project_id)
        with self._lock:
            self._lru[key] = _Entry(value, _now() + self._ttl)
        return dict(value) if value else None

    def get_chapter(
        self, project_id: str, chapter_id: str,
    ) -> dict[str, Any] | None:
        """Return the cached chapter, falling through to ``adapter`` on miss."""
        key = _CHAP_PREFIX + f"{project_id}:{chapter_id}"
        with self._lock:
            entry = self._lru_get(key)
            if entry is not None:
                self.hits += 1
                return dict(entry.value) if entry.value else None
            self.misses += 1
        value = self._adapter.get_chapter(project_id, chapter_id)
        with self._lock:
            self._lru[key] = _Entry(value, _now() + self._ttl)
        return dict(value) if value else None

    # ------------------------------------------------------------------
    # Invalidate API — caller MUST call this after every write
    # ------------------------------------------------------------------

    def invalidate(
        self, project_id: str, chapter_id: str | None = None,
    ) -> None:
        """Bust the cache entry for one project (or one chapter)."""
        with self._lock:
            if chapter_id is None:
                self._lru.pop(_PROJ_PREFIX + project_id, None)
                # No way to enumerate chapter keys without an extra
                # index, so chapter keys for this project stay until
                # their TTL expires; the next miss repopulates them
                # and the write-side ``upsert_chapter`` will set the
                # new body, so the stale window is bounded by TTL.
                return
            self._lru.pop(_CHAP_PREFIX + f"{project_id}:{chapter_id}", None)

    def clear(self) -> None:
        """Wipe the entire cache (used by tests + cold-start hooks)."""
        with self._lock:
            self._lru.clear()
            self.hits = 0
            self.misses = 0
            self.expirations = 0

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _lru_get(self, key: str) -> _Entry | None:
        """Return the entry for ``key`` or ``None``; evict if expired."""
        try:
            entry = self._lru[key]
        except KeyError:
            return None
        if entry.expires_at <= _now():
            # Expired — evict + treat as miss.
            try:
                del self._lru[key]
            except KeyError:
                pass
            self.expirations += 1
            return None
        return entry

    @property
    def hit_ratio(self) -> float:
        """Hit ratio over the cache's lifetime (0.0 if no reads yet)."""
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total


def _now() -> float:
    """Monotonic clock for TTL bookkeeping (immune to wall-clock skew)."""
    return time.monotonic()


__all__ = [
    "MemoryCache",
    "PROJ_PREFIX",
    "CHAP_PREFIX",
]


# Backwards-compatible module-level constants (used by external callers).
PROJ_PREFIX = _PROJ_PREFIX
CHAP_PREFIX = _CHAP_PREFIX
