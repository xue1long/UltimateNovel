"""L2 adapter — thin facade over ``memory_pkg`` (5-tier state store).

Phase 4 W1 ships an in-process stub so the monolith is importable in
environments where the ``memory_pkg`` dependency cannot be installed
(e.g. lightweight CI runners, or when W2 swaps to a different store).

The stub keeps an in-memory ``dict[str, JSONState-like]`` keyed by
project_id; production wires through to the real package via
:func:`build_default_memory_adapter`.

Interface
---------
* :meth:`MemoryAdapter.create_project` — register a new project.
* :meth:`MemoryAdapter.get_project`     — return project metadata or None.
* :meth:`MemoryAdapter.list_projects`   — return all known projects.
* :meth:`MemoryAdapter.upsert_chapter`  — attach chapter to project state.
* :meth:`MemoryAdapter.get_chapter`     — return chapter payload or None.
* :meth:`MemoryAdapter.list_chapters`   — return chapters for a project.
* :meth:`MemoryAdapter.get_state`       — return the full state dict for a project.
"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Protocol


class MemoryAdapter(Protocol):
    """The contract every L2 adapter must satisfy."""

    provider_id: str

    def create_project(self, name: str, description: str = "") -> dict[str, Any]: ...
    def get_project(self, project_id: str) -> dict[str, Any] | None: ...
    def list_projects(self) -> list[dict[str, Any]]: ...
    def upsert_chapter(self, project_id: str, chapter: dict[str, Any]) -> dict[str, Any]: ...
    def get_chapter(self, project_id: str, chapter_id: str) -> dict[str, Any] | None: ...
    def list_chapters(self, project_id: str) -> list[dict[str, Any]]: ...
    def get_state(self, project_id: str) -> dict[str, Any]: ...


def _utc_now_iso() -> str:
    """UTC ISO-8601 timestamp with 'Z' suffix."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class _StubMemoryAdapter:
    """Phase 4 W1 in-process memory adapter.

    Thread-safe; protects the in-memory dict with an :class:`RLock`.
    Storage is process-local and lost on restart — by design for W1.
    """

    provider_id = "stub-memory"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._projects: dict[str, dict[str, Any]] = {}
        self._chapters: dict[str, dict[str, dict[str, Any]]] = {}

    # -- project-level -------------------------------------------------------

    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        with self._lock:
            project_id = name.lower().replace(" ", "-") or uuid.uuid4().hex[:8]
            # Avoid collision: append a short suffix if needed.
            base = project_id
            n = 1
            while project_id in self._projects:
                n += 1
                project_id = f"{base}-{n}"
            project = {
                "id": project_id,
                "name": name,
                "description": description,
                "created_at": _utc_now_iso(),
            }
            self._projects[project_id] = project
            self._chapters.setdefault(project_id, {})
            return dict(project)

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            proj = self._projects.get(project_id)
            return dict(proj) if proj is not None else None

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(p) for p in self._projects.values()]

    # -- chapter-level -------------------------------------------------------

    def upsert_chapter(self, project_id: str, chapter: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            bucket = self._chapters.setdefault(project_id, {})
            chapter_id = str(chapter.get("chapter_id") or uuid.uuid4().hex[:8])
            now = _utc_now_iso()
            existing = bucket.get(chapter_id, {})
            merged = {
                **existing,
                **chapter,
                "project_id": project_id,
                "chapter_id": chapter_id,
                "state": chapter.get("state") or existing.get("state") or "draft",
                "created_at": existing.get("created_at") or now,
                "updated_at": now,
                "word_count": len(str(chapter.get("body_md", "")).split()),
            }
            bucket[chapter_id] = merged
            return dict(merged)

    def get_chapter(self, project_id: str, chapter_id: str) -> dict[str, Any] | None:
        with self._lock:
            chap = self._chapters.get(project_id, {}).get(chapter_id)
            return dict(chap) if chap is not None else None

    def list_chapters(self, project_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(c) for c in self._chapters.get(project_id, {}).values()]

    # -- state aggregate -----------------------------------------------------

    def get_state(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            project = self._projects.get(project_id)
            if project is None:
                return {"project_id": project_id, "chapters": [], "current_state": "draft"}
            return {
                "project_id": project_id,
                "chapters": self.list_chapters(project_id),
                "current_state": "draft",
                "overdue_foreshadows": [],
            }


def build_default_memory_adapter() -> MemoryAdapter:
    """Factory: try the real ``memory_pkg`` package, fall back to the stub.

    W2 will swap to a persisted adapter (e.g. ``memory_pkg.JSONState``)
    backed by a per-project directory; for W1 the in-memory stub is
    sufficient to back the HTTP routes.
    """
    try:
        # TODO: real impl — use memory_pkg.JSONState on a per-project file.
        from memory_pkg import JSONState  # type: ignore[import-not-found]

        class _RealAdapter:
            provider_id = "memory-pkg"

            def __init__(self) -> None:
                # No path provided; defer to stub semantics for Phase 4 W1.
                self._inner = _StubMemoryAdapter()

            # Delegate to the stub for the W1 surface; production impl lives
            # in W2 once per-project paths are wired through settings.
            def create_project(self, *a: Any, **kw: Any) -> dict[str, Any]:
                return self._inner.create_project(*a, **kw)

            def get_project(self, *a: Any, **kw: Any) -> dict[str, Any] | None:
                return self._inner.get_project(*a, **kw)

            def list_projects(self, *a: Any, **kw: Any) -> list[dict[str, Any]]:
                return self._inner.list_projects(*a, **kw)

            def upsert_chapter(self, *a: Any, **kw: Any) -> dict[str, Any]:
                return self._inner.upsert_chapter(*a, **kw)

            def get_chapter(self, *a: Any, **kw: Any) -> dict[str, Any] | None:
                return self._inner.get_chapter(*a, **kw)

            def list_chapters(self, *a: Any, **kw: Any) -> list[dict[str, Any]]:
                return self._inner.list_chapters(*a, **kw)

            def get_state(self, *a: Any, **kw: Any) -> dict[str, Any]:
                return self._inner.get_state(*a, **kw)

        # Touch the symbol so the import isn't flagged as unused.
        _ = JSONState
        return _RealAdapter()
    except Exception:
        return _StubMemoryAdapter()
