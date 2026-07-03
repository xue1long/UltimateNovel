"""Prompt-cache layer for the L1 Provider Adapter.

The cache is a *byte-identical segment store* keyed by the SHA-256 of the
``cacheable_rules_segment`` field on ``ChatRequest``. Hits let providers
attach a ``cache_control: ephemeral`` block to the matching content, which
slashes input-token cost on Anthropic (and any future provider that
supports a similar prefix-caching contract).

This module is intentionally tiny — the cache is a thin prefix-lookup
table, not a semantic embedding store. Phase 2 may add embedding-based
caching as a second tier.
"""
from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from typing import Optional


class PromptCache:
    """LRU cache mapping segment-bytes -> cache key (which == the SHA-256).

    The cache is process-local. The size cap (``max_size``) bounds memory
    use; on overflow the oldest segment is evicted. Entries are stored by
    the SHA-256 of the byte content, so two semantically-equal but
    different-byte sequences will not collide.
    """

    def __init__(self, max_size: int = 1000) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._max_size = max_size
        # OrderedDict preserves insertion order; we re-insert on hit to mark recency.
        self._store: "OrderedDict[str, str]" = OrderedDict()
        self._lock = threading.Lock()

    # ---- public API -------------------------------------------------------

    def lookup(self, segment: str) -> str | None:
        """Return the cache key if ``segment`` was previously stored, else None.

        A hit also marks the entry as most-recently used.
        """
        if segment is None:
            return None
        key = self._hash(segment)
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
                return self._store[key]
            return None

    def store(self, segment: str) -> str:
        """Store ``segment`` and return its cache key.

        The cache key is the SHA-256 of the segment bytes. Storing an
        already-present segment is a no-op (and refreshes recency).
        """
        if segment is None:
            raise ValueError("cannot cache None segment")
        key = self._hash(segment)
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
                return key
            self._store[key] = key
            if len(self._store) > self._max_size:
                self._store.popitem(last=False)  # evict LRU
            return key

    # ---- introspection ---------------------------------------------------

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    def __contains__(self, segment: object) -> bool:
        if not isinstance(segment, str):
            return False
        return self.lookup(segment) is not None

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    @property
    def max_size(self) -> int:
        return self._max_size

    # ---- internals --------------------------------------------------------

    @staticmethod
    def _hash(segment: str) -> str:
        # SHA-256 hex digest — 64 chars, safe in JSON / log lines.
        return hashlib.sha256(segment.encode("utf-8")).hexdigest()


# A process-wide singleton — convenient for callers that just want
# "the cache" without injecting a dependency. Tests should instantiate
# their own to avoid cross-test contamination.
_default_cache: Optional[PromptCache] = None
_default_lock = threading.Lock()


def get_default_cache(max_size: int = 1000) -> PromptCache:
    """Return the process-wide singleton cache (lazily created)."""
    global _default_cache
    with _default_lock:
        if _default_cache is None:
            _default_cache = PromptCache(max_size=max_size)
        return _default_cache


def reset_default_cache() -> None:
    """Drop the singleton — tests only."""
    global _default_cache
    with _default_lock:
        _default_cache = None


__all__ = ["PromptCache", "get_default_cache", "reset_default_cache"]
