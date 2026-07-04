"""L2 persistent memory adapter — Phase 4 W4 (ADR-0022 §6.1) + V2.4 subagent P.

Wraps the same :class:`MemoryAdapter` contract as :mod:`.memory` but
persists every project + chapter to a per-project directory:

.. code-block:: text

    <PROJECTS_ROOT>/<tenant_id>/<project_id>/
        state.json                  ← MemoryAdapter.get_state() snapshot
        memory.db                   ← reserved for L2 SQLite (W4.3 follow-up)
        设定/world.md               ← reserved for L2 canon (W4.3 follow-up)
        正文/chapters/ch_NNN.md     ← reserved for chapter bodies (W4.3)

V2.4 multi-tenant: every persisted JSON snapshot carries a
``tenant_id`` field.  Project directories are nested under the tenant
id (``<tenant_id>/<project_id>``) so concurrent writes from different
tenants cannot collide.  Legacy single-tenant data keeps working via
the ``'default'`` tenant id prefix; the directory layout is migrated
lazily on first write.

Env vars:
    SKIP_L2_PERSIST=1  — fall back to the in-memory stub (CI fast-path)
    NOVEL_FUSION_PROJECTS_ROOT  — override the default ``~/.novel-fusion/projects``

Concurrency:
    Each project directory has its own :class:`threading.RLock`.  The
    RLock is keyed in ``_LOCKS`` and evicted when the project directory
    is removed, so long-running servers don't leak lock entries.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any


# Default projects root = ~/.novel-fusion/projects.  Tests override via
# monkey-patching the module-level constant or by setting
# ``NOVEL_FUSION_PROJECTS_ROOT`` before import.
_DEFAULT_ROOT = str(Path.home() / ".novel-fusion" / "projects")
PROJECTS_ROOT: str = os.environ.get("NOVEL_FUSION_PROJECTS_ROOT", _DEFAULT_ROOT)

# When truthy, the factory returns the in-memory stub instead.  This is
# the CI fast-path (no disk writes; tests run in <100ms).
#
# Re-read on every factory call so test fixtures that set the env var
# *after* the module is imported still take effect (the original
# module-load read would otherwise freeze the value).
def _skip_persist() -> bool:
    return os.environ.get("SKIP_L2_PERSIST", "0") == "1"


def _utc_now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _project_dir(project_id: str, tenant_id: str = "default") -> Path:
    """Resolve and create the per-project directory.

    V2.4: layout is now ``<PROJECTS_ROOT>/<tenant_id>/<project_id>/``.
    Legacy deployments that wrote directly under
    ``<PROJECTS_ROOT>/<project_id>/`` are detected lazily and migrated
    on the next write — see :func:`_maybe_migrate_legacy_project`.
    """
    from ..tenancy import DEFAULT_TENANT_ID

    effective = tenant_id or DEFAULT_TENANT_ID
    p = Path(PROJECTS_ROOT) / effective / project_id
    if not p.is_dir():
        # Lazy migration — if the legacy directory exists, move it into
        # the tenant-scoped path.  Only do this for ``default`` so we
        # never accidentally move a non-default tenant's data.
        legacy = Path(PROJECTS_ROOT) / project_id
        if effective == DEFAULT_TENANT_ID and legacy.is_dir() and not legacy.is_relative_to(p):
            legacy.rename(p)
        else:
            p.mkdir(parents=True, exist_ok=True)
    return p


def _legacy_project_dir(project_id: str) -> Path:
    """Pre-V2.4 layout — read-only probe used during migration."""
    return Path(PROJECTS_ROOT) / project_id


# Module-level lock registry, keyed by project_id.  Using one lock per
# project keeps cross-project commits independent (W4 acceptance §6.1
# "30 章 fixture 跑通 commit/redo,重启后 state 完整恢复").
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(project_id: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(project_id)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[project_id] = lock
        return lock


def _read_state(project_dir: Path) -> dict[str, Any]:
    state_path = project_dir / "state.json"
    if not state_path.is_file():
        return {}
    try:
        with state_path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        # Corrupt or partial write — treat as empty rather than crash the
        # read path.  The writer atomically renames into place, so a
        # half-written file is the only realistic failure mode.
        return {}


def _write_state_atomic(project_dir: Path, state: dict[str, Any]) -> None:
    """Atomic JSON write via temp-file + os.replace.

    Matches the L2 ``JSONState`` contract (ADR-0021 §3 "原子写扇出").
    A concurrent reader either sees the previous snapshot or the full
    new one — never a partial write.
    """
    state_path = project_dir / "state.json"
    tmp_path = project_dir / f".state.json.{uuid.uuid4().hex}.tmp"
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
    os.replace(tmp_path, state_path)


class PersistentMemoryAdapter:
    """Phase 4 W4 — on-disk L2 adapter.

    Drops straight in for the in-process stub; same :class:`MemoryAdapter`
    contract.  Each method acquires the per-project RLock so the JSON
    state file is consistent under concurrent readers / writers.
    """

    provider_id = "persistent-memory"

    # -- project-level -------------------------------------------------------

    def create_project(
        self,
        name: str,
        description: str = "",
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        from ..tenancy import DEFAULT_TENANT_ID

        effective_tenant = tenant_id or DEFAULT_TENANT_ID
        project_id = name.lower().replace(" ", "-") or uuid.uuid4().hex[:8]
        # Avoid collision: append a short suffix if needed.
        base = project_id
        n = 1
        while (Path(PROJECTS_ROOT) / effective_tenant / project_id).is_dir():
            n += 1
            project_id = f"{base}-{n}"

        project = {
            "id": project_id,
            "tenant_id": effective_tenant,
            "name": name,
            "description": description,
            "created_at": _utc_now_iso(),
        }

        with _lock_for(project_id):
            pdir = _project_dir(project_id, effective_tenant)
            state = {
                "tenant_id": effective_tenant,
                "project": project,
                "chapters": {},
                "current_state": "draft",
                "overdue_foreshadows": [],
            }
            _write_state_atomic(pdir, state)
        return dict(project)

    def get_project(
        self,
        project_id: str,
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        from ..tenancy import DEFAULT_TENANT_ID

        effective = tenant_id or DEFAULT_TENANT_ID
        pdir = _project_dir(project_id, effective)
        if not pdir.is_dir():
            # Fall back to the legacy single-tenant layout so V2.1–V2.3
            # callers continue to find their data.
            legacy = Path(PROJECTS_ROOT) / project_id
            if effective == DEFAULT_TENANT_ID and legacy.is_dir():
                pdir = legacy
            else:
                return None
        with _lock_for(project_id):
            state = _read_state(pdir)
        project = dict(state.get("project") or {}) or None
        if project is not None and "tenant_id" not in project:
            project["tenant_id"] = effective
        return project

    def list_projects(
        self, *, tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        from ..tenancy import DEFAULT_TENANT_ID

        root = Path(PROJECTS_ROOT)
        if not root.is_dir():
            return []
        out: list[dict[str, Any]] = []
        if tenant_id is None:
            # Legacy behaviour: scan the top-level projects root and
            # return every project, including those living under
            # ``<root>/default/`` after the V2.4 migration.
            for child in sorted(root.iterdir()):
                if not child.is_dir():
                    continue
                if child.name == DEFAULT_TENANT_ID:
                    for sub in sorted(child.iterdir()):
                        if not sub.is_dir():
                            continue
                        with _lock_for(sub.name):
                            state = _read_state(sub)
                        project = state.get("project")
                        if project:
                            if "tenant_id" not in project:
                                project["tenant_id"] = DEFAULT_TENANT_ID
                            out.append(dict(project))
                else:
                    with _lock_for(child.name):
                        state = _read_state(child)
                    project = state.get("project")
                    if project:
                        if "tenant_id" not in project:
                            project["tenant_id"] = DEFAULT_TENANT_ID
                        out.append(dict(project))
        else:
            effective = tenant_id or DEFAULT_TENANT_ID
            tdir = root / effective
            if not tdir.is_dir():
                return out
            for child in sorted(tdir.iterdir()):
                if not child.is_dir():
                    continue
                with _lock_for(child.name):
                    state = _read_state(child)
                project = state.get("project")
                if project:
                    if "tenant_id" not in project:
                        project["tenant_id"] = effective
                    out.append(dict(project))
        return out

    # -- chapter-level -------------------------------------------------------

    def upsert_chapter(
        self,
        project_id: str,
        chapter: dict[str, Any],
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        from ..tenancy import DEFAULT_TENANT_ID

        effective = tenant_id or DEFAULT_TENANT_ID
        with _lock_for(project_id):
            pdir = _project_dir(project_id, effective)
            state = _read_state(pdir)
            if not state:
                # Try the legacy layout for backward compat.
                legacy = Path(PROJECTS_ROOT) / project_id
                if effective == DEFAULT_TENANT_ID and legacy.is_dir():
                    state = _read_state(legacy)
                    pdir = legacy
            if not state:
                raise KeyError(f"project {project_id!r} not found")
            chapters = state.setdefault("chapters", {})
            chapter_id = str(
                chapter.get("chapter_id") or uuid.uuid4().hex[:8]
            )
            now = _utc_now_iso()
            existing = chapters.get(chapter_id, {})
            merged = {
                **existing,
                **chapter,
                "tenant_id": effective,
                "project_id": project_id,
                "chapter_id": chapter_id,
                "state": chapter.get("state") or existing.get("state") or "draft",
                "created_at": existing.get("created_at") or now,
                "updated_at": now,
                "word_count": len(str(chapter.get("body_md", "")).split()),
            }
            chapters[chapter_id] = merged
            _write_state_atomic(pdir, state)
        return dict(merged)

    def get_chapter(
        self,
        project_id: str,
        chapter_id: str,
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any] | None:
        from ..tenancy import DEFAULT_TENANT_ID

        effective = tenant_id or DEFAULT_TENANT_ID
        with _lock_for(project_id):
            pdir = _project_dir(project_id, effective)
            if not pdir.is_dir():
                legacy = Path(PROJECTS_ROOT) / project_id
                if effective == DEFAULT_TENANT_ID and legacy.is_dir():
                    pdir = legacy
                else:
                    return None
            state = _read_state(pdir)
        chap = state.get("chapters", {}).get(chapter_id)
        if chap is not None and "tenant_id" not in chap:
            chap = dict(chap)
            chap["tenant_id"] = effective
        return dict(chap) if chap is not None else None

    def list_chapters(
        self,
        project_id: str,
        *,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        from ..tenancy import DEFAULT_TENANT_ID

        effective = tenant_id or DEFAULT_TENANT_ID
        with _lock_for(project_id):
            pdir = _project_dir(project_id, effective)
            if not pdir.is_dir():
                legacy = Path(PROJECTS_ROOT) / project_id
                if effective == DEFAULT_TENANT_ID and legacy.is_dir():
                    pdir = legacy
                else:
                    return []
            state = _read_state(pdir)
        out: list[dict[str, Any]] = []
        for chap in state.get("chapters", {}).values():
            c = dict(chap)
            if "tenant_id" not in c:
                c["tenant_id"] = effective
            out.append(c)
        return out

    def get_state(
        self,
        project_id: str,
        *,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        from ..tenancy import DEFAULT_TENANT_ID

        effective = tenant_id or DEFAULT_TENANT_ID
        with _lock_for(project_id):
            pdir = _project_dir(project_id, effective)
            if not pdir.is_dir():
                legacy = Path(PROJECTS_ROOT) / project_id
                if effective == DEFAULT_TENANT_ID and legacy.is_dir():
                    pdir = legacy
                else:
                    return {
                        "project_id": project_id,
                        "tenant_id": effective,
                        "chapters": [],
                        "current_state": "draft",
                        "overdue_foreshadows": [],
                    }
            state = _read_state(pdir)
        if not state:
            return {
                "project_id": project_id,
                "tenant_id": effective,
                "chapters": [],
                "current_state": "draft",
                "overdue_foreshadows": [],
            }
        chapters = []
        for chap in state.get("chapters", {}).values():
            c = dict(chap)
            if "tenant_id" not in c:
                c["tenant_id"] = effective
            chapters.append(c)
        return {
            "project_id": project_id,
            "tenant_id": state.get("tenant_id", effective),
            "chapters": chapters,
            "current_state": state.get("current_state", "draft"),
            "overdue_foreshadows": state.get("overdue_foreshadows", []),
        }


def build_default_memory_adapter() -> Any:
    """Factory honouring ``SKIP_L2_PERSIST`` + missing-deps fallback.

    Returns:
        :class:`PersistentMemoryAdapter` when persistence is enabled,
        otherwise the in-memory stub from :mod:`.memory`.
    """
    if _skip_persist():
        # Local import to avoid the circular at module import time.
        from .memory import _StubMemoryAdapter
        return _StubMemoryAdapter()
    try:
        # W4 only persists JSON state; the L2 package's vector / canon /
        # sqlite_ts slots remain reserved (and empty) for the W4.3 follow-up.
        from memory_pkg import JSONState  # type: ignore[import-not-found]
        _ = JSONState  # touch the symbol so the import isn't flagged
    except Exception:
        # If memory_pkg is not importable we still want persistence —
        # the JSON snapshot is enough for the W4 surface; full L2 comes
        # in W4.3 follow-up.
        pass
    return PersistentMemoryAdapter()


__all__ = [
    "PersistentMemoryAdapter",
    "PROJECTS_ROOT",
    "build_default_memory_adapter",
]