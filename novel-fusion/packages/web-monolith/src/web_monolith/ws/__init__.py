"""WebSocket progress event contract — Phase 4 W4.

The L3 orchestrator emits :class:`ProgressEvent` instances as a chapter
flows through the 11-state machine.  The WS layer fans them out to
browsers subscribed via ``/ws/projects/{pid}/chapters/{cid}/progress``.

Four canonical event kinds per ADR-0022 §6.1 (V1.7 WS contract):

* ``commit``  — chapter committed to L2 (state transition succeeded)
* ``revise``  — revise loop fired (round 1..3, with ``round`` field)
* ``gate``    — L5 quality gate produced a verdict
* ``failed``  — terminal failure (3-round revise exhausted / persist blocked)

V1.8 (ADR-0024 §6) extends the contract with six ADDITIVE publishing-pipeline
kinds — the four V1.7 kinds above are unchanged and remain the orchestrator's
exclusive domain. The new kinds let the L8 publishing packages report live
progress on the editorial dashboard:

* ``chapter-rendered``  — informational: chapter rendering step finished
  (latex PDF / multi-volume / bibliography resolution / index build).
* ``pdf-exported``      — full project (or volume) PDF written to disk.
* ``epub-built``        — EPUB file produced from a chapter list.
* ``mp3-synthesized``   — TTS audio chunk (Edge or ElevenLabs) ready.
* ``cover-fetched``     — fal.ai cover image downloaded (cache or live).
* ``scheduler-tick``    — APScheduler fired the daily commit job.

The V1.7 four-kind contract is NOT broken: clients that only recognise the
V1.7 set simply ignore the new kinds.  The ``round`` field bound (1..3) still
applies ONLY to ``revise`` events; the publishing kinds carry no ``round``.

Wire format (JSON):

.. code-block:: json

    {
      "kind": "commit",
      "ts": "2026-07-04T12:34:56.789Z",
      "project_id": "proj-001",
      "chapter_id": "ch_005",
      "round": 1,
      "payload": {"commit_id": "ch_005-20260704T123456Z"},
      "progress": {"current": 3, "total": 5}
    }

``progress.current`` / ``progress.total`` drive the UI progress bar;
``round`` only appears on ``revise`` events.

The dataclass is stdlib-only so the WS module has no third-party deps
beyond FastAPI (already required by the FastAPI app factory).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Literal


ProgressKind = Literal[
    # V1.7 WS contract — 4 canonical orchestrator kinds (ADR-0022 §6.1)
    "commit",
    "revise",
    "gate",
    "failed",
    # V1.8 publishing pipeline kinds — additive (ADR-0024 §6)
    "chapter-rendered",
    "pdf-exported",
    "epub-built",
    "mp3-synthesized",
    "cover-fetched",
    "scheduler-tick",
]


def _utc_now_iso_ms() -> str:
    """UTC ISO-8601 with millisecond precision + 'Z' suffix."""
    # time.strftime lacks %3N, so we format via the tuple form.
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + \
        f".{int((time.time() % 1) * 1000):03d}Z"


@dataclass(frozen=True)
class ProgressEvent:
    """Immutable event emitted by L3 → broadcast to WS subscribers.

    Attributes:
        kind: One of "commit" / "revise" / "gate" / "failed".
        ts: Wall-clock timestamp in UTC ISO-8601 with ms precision.
        project_id: Project scope; ``*`` for global events (rare).
        chapter_id: Chapter scope; ``*`` for project-wide events.
        event_id: Stable unique id (uuid4 hex) — clients can dedupe on it.
        round: Revision round (1..3); omitted unless ``kind == "revise"``.
        payload: Event-specific body (commit_id / verdict / error msg).
        progress: ``{"current": N, "total": M}`` for progress-bar UI.
    """

    kind: ProgressKind
    project_id: str
    chapter_id: str
    payload: dict[str, Any] = field(default_factory=dict)
    round: int | None = None
    progress: dict[str, int] = field(default_factory=lambda: {"current": 0, "total": 0})
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ts: str = field(default_factory=_utc_now_iso_ms)

    def __post_init__(self) -> None:
        _ALLOWED_KINDS = frozenset({
            # V1.7 WS contract — 4 canonical orchestrator kinds
            "commit", "revise", "gate", "failed",
            # V1.8 additive publishing kinds (ADR-0024 §6)
            "chapter-rendered", "pdf-exported", "epub-built",
            "mp3-synthesized", "cover-fetched", "scheduler-tick",
        })
        if self.kind not in _ALLOWED_KINDS:
            raise ValueError(
                f"ProgressEvent.kind must be one of {sorted(_ALLOWED_KINDS)}; "
                f"got {self.kind!r}"
            )
        if not isinstance(self.project_id, str) or not self.project_id:
            raise ValueError("ProgressEvent.project_id must be non-empty str")
        if not isinstance(self.chapter_id, str) or not self.chapter_id:
            raise ValueError("ProgressEvent.chapter_id must be non-empty str")
        # ``round`` only applies to V1.7 ``revise`` events; the 1..3 cap is
        # the 3-round revise loop bound from ADR-0003 §3.4.  Publishing kinds
        # do NOT carry a round — they emit at most once per operation.
        if self.round is not None and self.kind != "revise":
            # Silently drop for publishing kinds to keep call sites simple;
            # for V1.7 kinds other than ``revise``, the field MUST be unset.
            if self.round is not None:
                # Allowed for ``revise`` only; reject for the other V1.7 kinds.
                if self.kind in {"commit", "gate", "failed"}:
                    raise ValueError(
                        f"ProgressEvent.round may only be set when kind == 'revise'; "
                        f"got kind={self.kind!r}, round={self.round}"
                    )
                # For publishing kinds, ignore ``round`` silently — kept
                # permissive so call sites don't need a kind-specific branch.
                object.__setattr__(self, "round", None)
        if self.round is not None and (self.round < 1 or self.round > 3):
            raise ValueError(
                f"ProgressEvent.round must be in 1..3 (3-round revise cap "
                f"per ADR-0003 §3.4); got {self.round}"
            )

    def to_wire(self) -> dict[str, Any]:
        """Serialise to the wire dict (omit ``round`` if None)."""
        d = asdict(self)
        if self.round is None:
            d.pop("round", None)
        return d


def build_progress_event(
    kind: ProgressKind,
    project_id: str,
    chapter_id: str,
    *,
    payload: dict[str, Any] | None = None,
    round: int | None = None,
    current: int = 0,
    total: int = 0,
) -> ProgressEvent:
    """Convenience builder for the L3 orchestrator side.

    Example::

        build_progress_event(
            "commit", "proj-001", "ch_005",
            payload={"commit_id": "ch_005-20260704T123456Z"},
            current=3, total=5,
        )
    """
    return ProgressEvent(
        kind=kind,
        project_id=project_id,
        chapter_id=chapter_id,
        payload=payload or {},
        round=round,
        progress={"current": current, "total": total},
    )


__all__ = [
    "ProgressEvent",
    "ProgressKind",
    "build_progress_event",
    "EventBus",
    "RedisEventBus",
    "emit",
    "emit_publishing_event",
    "get_event_bus",
    "init_event_bus",
    "is_redis_mode",
    "router",
    "set_event_bus",
    "shutdown_event_bus",
]

# Re-export the WS router so :mod:`web_monolith.main` can ``include_router``.
# Imported lazily to keep the dataclass module side-effect-free for tests
# that only need :class:`ProgressEvent`.
from .progress import (  # noqa: E402  (import after __all__)
    EventBus,
    emit,
    emit_publishing_event,
    get_event_bus,
    init_event_bus,
    is_redis_mode,
    router,
    set_event_bus,
    shutdown_event_bus,
)
from .redis_bus import RedisEventBus  # noqa: E402  (import after __all__)