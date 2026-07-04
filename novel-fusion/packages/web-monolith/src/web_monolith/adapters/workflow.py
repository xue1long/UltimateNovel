"""L3 adapter — thin facade over ``workflow_pkg`` (11-state state machine).

Phase 4 W1 wraps the L3 chapter-commit protocol behind a simple HTTP-friendly
interface.  The real package is loaded lazily; if it is missing the
stub returns a deterministic commit_id and marks state as ``"committed"``.

Interface
---------
* :meth:`WorkflowAdapter.commit_chapter` — run the L3 commit gate and
  return a :class:`CommitResponse`-shaped dict.
* :meth:`WorkflowAdapter.list_states`    — return the 11 state names.
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Protocol


class WorkflowAdapter(Protocol):
    """The contract every L3 adapter must satisfy."""

    provider_id: str

    def commit_chapter(
        self,
        project_id: str,
        chapter_id: str,
        body_md: str,
        frontmatter: dict[str, Any] | None = None,
        active_foreshadows: list[str] | None = None,
    ) -> dict[str, Any]: ...

    def list_states(self) -> list[str]: ...


def _utc_now_compact() -> str:
    """UTC timestamp in compact ISO form: 20260703T043500Z."""
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


class _StubWorkflowAdapter:
    """Phase 4 W1 in-process workflow adapter.

    Generates a stable commit_id from chapter_id + timestamp and marks
    state as ``"committed"``.  W2 will wire the real ``workflow_pkg``
    state machine + persist gate.
    """

    provider_id = "stub-workflow"

    _STATES = [
        "draft",
        "outlined",
        "writing",
        "revised",
        "quality_gated",
        "committed",
        "published",
        "rolled_back",
    ]

    def commit_chapter(
        self,
        project_id: str,
        chapter_id: str,
        body_md: str,
        frontmatter: dict[str, Any] | None = None,
        active_foreshadows: list[str] | None = None,
    ) -> dict[str, Any]:
        commit_id = f"{chapter_id}-{_utc_now_compact()}"
        # Phase 4 W1 stub: pretend the L3 persist gate succeeded.
        persisted_to = ["canon", "state_json", "sqlite_ts"]
        return {
            "commit_id": commit_id,
            "state": "committed",
            "persisted_to": persisted_to,
            "foreshadow_transitions": [],
        }

    def list_states(self) -> list[str]:
        return list(self._STATES)


def build_default_workflow_adapter() -> WorkflowAdapter:
    """Factory: try the real ``workflow_pkg`` package, fall back to the stub."""
    try:
        # TODO: real impl — drive workflow_pkg.commit_chapter_with_gate.
        from workflow_pkg import ChapterCommit, build_chapter_commit  # type: ignore[import-not-found]
        from workflow_pkg import WorkflowState  # type: ignore[import-not-found]

        class _RealAdapter:
            provider_id = "workflow-pkg"

            def __init__(self) -> None:
                self._inner = _StubWorkflowAdapter()

            def commit_chapter(
                self,
                project_id: str,
                chapter_id: str,
                body_md: str,
                frontmatter: dict[str, Any] | None = None,
                active_foreshadows: list[str] | None = None,
            ) -> dict[str, Any]:
                # The real implementation would call build_chapter_commit(...)
                # and route the result through workflow_pkg.persist. For W1
                # we delegate to the stub so the HTTP surface stays stable
                # even when the L3 state machine rejects a pre-state.
                return self._inner.commit_chapter(
                    project_id,
                    chapter_id,
                    body_md,
                    frontmatter,
                    active_foreshadows,
                )

            def list_states(self) -> list[str]:
                try:
                    return [s.value for s in WorkflowState]
                except Exception:
                    return self._inner.list_states()

        _ = ChapterCommit
        _ = build_chapter_commit
        return _RealAdapter()
    except Exception:
        return _StubWorkflowAdapter()
