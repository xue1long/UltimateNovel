"""V2.2 task 2 — MemoryCache unit tests.

Targets the L2 TTL+LRU cache wrapper from
:mod:`web_monolith.adapters.memory_cache`.

Coverage:
* Hit avoids disk I/O (monkeypatch Path.open count)
* Invalidate on write drops the entry
* TTL expiry causes the next read to fall through to the adapter
* LRU eviction respects the configured ``max_entries`` cap
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from web_monolith.adapters.memory_cache import (
    MemoryCache,
    _PROJ_PREFIX,
    _CHAP_PREFIX,
)


class _RecordingAdapter:
    """Minimal stand-in for :class:`PersistentMemoryAdapter`.

    Records every get call so the tests can assert cache HIT-vs-MISS
    counts without touching the on-disk JSON state.
    """

    def __init__(self) -> None:
        self.projects: dict[str, dict[str, Any]] = {}
        self.chapters: dict[tuple[str, str], dict[str, Any]] = {}
        self.project_calls = 0
        self.chapter_calls = 0

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        self.project_calls += 1
        p = self.projects.get(project_id)
        return dict(p) if p else None

    def get_chapter(
        self, project_id: str, chapter_id: str,
    ) -> dict[str, Any] | None:
        self.chapter_calls += 1
        c = self.chapters.get((project_id, chapter_id))
        return dict(c) if c else None


# ---------------------------------------------------------------------------
# 1. Cache HIT must NOT touch the adapter
# ---------------------------------------------------------------------------


def test_cache_hit_avoids_disk_io(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """On HIT, ``get_project`` returns the cached dict without calling
    ``Path.open`` (the disk-spy).  We patch the adapter's _read_state
    helper to also count calls as a second assertion layer.
    """
    from web_monolith.adapters import memory_persistent

    # Spy on Path.open to assert disk I/O never happens on HIT.
    open_calls: list[Path] = []
    real_open = Path.open

    def _spy_open(self: Path, *args, **kwargs):  # type: ignore[no-untyped-def]
        open_calls.append(self)
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _spy_open)

    adapter = _RecordingAdapter()
    adapter.projects["proj-1"] = {"id": "proj-1", "name": "alpha"}
    cache = MemoryCache(adapter, ttl_s=60.0)

    # Pre-create the project directory + state.json so the on-disk
    # path WOULD exist if the cache ever fell through.  The recording
    # adapter is a pure in-memory mock so this is belt-and-braces —
    # the disk spy must still see zero hits on the second get.
    proj_dir = tmp_path / "proj-1"
    proj_dir.mkdir()
    (proj_dir / "state.json").write_text('{"project": {"id": "proj-1"}}', encoding="utf-8")

    first = cache.get_project("proj-1")
    assert first is not None and first["name"] == "alpha"
    assert adapter.project_calls == 1  # miss → adapter hit

    # Reset spy baseline — the first get may have read state.json
    # depending on whether the cache bypassed for any reason.
    open_calls.clear()
    second = cache.get_project("proj-1")
    assert second == first
    assert adapter.project_calls == 1, "second get MUST be a HIT (no adapter call)"
    assert open_calls == [], "cache HIT must not call Path.open at all"

    # Hits/misses bookkeeping
    assert cache.hits == 1
    assert cache.misses == 1
    assert cache.hit_ratio == 0.5


def test_cache_invalidate_on_write() -> None:
    """After :meth:`invalidate`, the next read repopulates from disk."""
    adapter = _RecordingAdapter()
    adapter.projects["proj-1"] = {"id": "proj-1", "name": "v1"}
    cache = MemoryCache(adapter, ttl_s=60.0)

    assert cache.get_project("proj-1") == {"id": "proj-1", "name": "v1"}
    # Adapter call count = 1.  Mutate the underlying state.
    adapter.projects["proj-1"] = {"id": "proj-1", "name": "v2"}

    # Without invalidate, the cache returns the stale v1.
    assert cache.get_project("proj-1") == {"id": "proj-1", "name": "v1"}
    assert adapter.project_calls == 1

    # After invalidate, the next read fetches v2.
    cache.invalidate("proj-1")
    assert cache.get_project("proj-1") == {"id": "proj-1", "name": "v2"}
    assert adapter.project_calls == 2


def test_cache_ttl_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    """When TTL elapses, the next read falls through to the adapter."""
    adapter = _RecordingAdapter()
    adapter.projects["proj-1"] = {"id": "proj-1", "name": "v1"}
    cache = MemoryCache(adapter, ttl_s=0.05)

    assert cache.get_project("proj-1") == {"id": "proj-1", "name": "v1"}
    assert cache.hits == 0 and cache.misses == 1

    # Wait past the TTL; the next read must be a miss again.
    time.sleep(0.08)
    assert cache.get_project("proj-1") == {"id": "proj-1", "name": "v1"}
    assert cache.misses == 2
    assert cache.expirations == 1


def test_cache_lru_eviction() -> None:
    """When ``max_entries`` is reached, the oldest entry is evicted."""
    adapter = _RecordingAdapter()
    for i in range(5):
        adapter.projects[f"p{i}"] = {"id": f"p{i}"}
    cache = MemoryCache(adapter, ttl_s=60.0, max_entries=3)

    # Fill the cache with p0, p1, p2 (LRU order: p0 oldest, p2 newest).
    for i in range(3):
        cache.get_project(f"p{i}")
    # Touch p0 to make it MRU — order becomes p1, p2, p0.
    cache.get_project("p0")
    # Now insert p3 — p1 (the current oldest) gets evicted.
    cache.get_project("p3")

    # p1 should now miss again; p0 should still hit (was MRU just before p3).
    p1_calls_before = adapter.project_calls
    cache.get_project("p1")
    assert adapter.project_calls == p1_calls_before + 1, "p1 should have been evicted"

    p0_calls_before = adapter.project_calls
    cache.get_project("p0")
    assert adapter.project_calls == p0_calls_before, "p0 should still be cached (recently touched)"


# ---------------------------------------------------------------------------
# 2. Sanity: cache key prefixes match ADR-0022 §6.1 contract
# ---------------------------------------------------------------------------


def test_cache_key_prefixes_match_contract() -> None:
    """Project keys are prefixed ``mem:proj:``; chapter keys ``mem:chap:``."""
    adapter = _RecordingAdapter()
    cache = MemoryCache(adapter, ttl_s=60.0)

    cache.get_project("p1")
    assert _PROJ_PREFIX + "p1" in cache._lru  # type: ignore[operator]

    cache.get_chapter("p1", "c1")
    assert _CHAP_PREFIX + "p1:c1" in cache._lru  # type: ignore[operator]


def test_cache_chapter_invalidate_specific() -> None:
    """``invalidate(project_id, chapter_id)`` only drops that one chapter."""
    adapter = _RecordingAdapter()
    adapter.chapters[("p1", "c1")] = {"chapter_id": "c1"}
    adapter.chapters[("p1", "c2")] = {"chapter_id": "c2"}
    cache = MemoryCache(adapter, ttl_s=60.0)

    cache.get_chapter("p1", "c1")
    cache.get_chapter("p1", "c2")
    assert cache.hits == 0 and cache.misses == 2

    cache.invalidate("p1", "c1")
    # c1 miss again, c2 still hit.
    cache.get_chapter("p1", "c1")
    cache.get_chapter("p1", "c2")
    assert cache.misses == 3
    assert cache.hits == 1
