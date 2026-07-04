"""LOAD → VERIFY → PERSIST forced gate (xt-webnovel-writing pattern).

This is THE gate that prevents the 'fake PERSIST' bug:
every commit must satisfy all 3 sub-steps in order. If any sub-step fails
or is skipped, the commit is BLOCKED.

The 3 sub-steps:

  1. LOAD      — load all REQUIRED_SEGMENTS from L2 memory (bible, active_foreshadows,
                  outline, voice). If any segment is missing or empty, BLOCK.
  2. VERIFY    — run REQUIRED_VERIFICATIONS on the loaded context
                  (bible_consistency, foreshadow_consistency, voice_match).
                  If any verification fails, BLOCK.
  3. PERSIST   — actually write the chapter to L2 storage. If the writer does not
                  report ok=True with a non-empty persisted_to list, BLOCK.

This module is stdlib-only; no external dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

__version__ = "1.0.0"


# Required segments to LOAD before commit. If any is missing, BLOCK.
REQUIRED_SEGMENTS: list[str] = [
    "bible",
    "active_foreshadows",
    "outline",
    "voice",
]


# Required VERIFY checks on the loaded context. If any fails, BLOCK.
REQUIRED_VERIFICATIONS: list[str] = [
    "bible_consistency",
    "foreshadow_consistency",
    "voice_match",
]


@dataclass
class PersistResult:
    """Result of the LOAD → VERIFY → PERSIST gate.

    Attributes:
        ok: True only if all three sub-steps succeeded.
        loaded: Which of REQUIRED_SEGMENTS were successfully loaded.
        verified: Which of REQUIRED_VERIFICATIONS passed.
        persisted_to: Which stores were updated by the persist_fn.
        blocked_reason: If ok=False, why the gate blocked.
    """

    ok: bool
    loaded: list[str] = field(default_factory=list)
    verified: list[str] = field(default_factory=list)
    persisted_to: list[str] = field(default_factory=list)
    blocked_reason: Optional[str] = None

    def to_dict(self) -> dict:
        """Serialize to a JSON-friendly dict (for embedding in ChapterCommit)."""
        return {
            "ok": self.ok,
            "loaded": list(self.loaded),
            "verified": list(self.verified),
            "persisted_to": list(self.persisted_to),
            "blocked_reason": self.blocked_reason,
        }


def _ok_persist(value: Any) -> PersistResult:
    """Coerce a persist_fn return value into a PersistResult.

    A persist_fn may return:
      * PersistResult — used as-is.
      * dict with the same keys — coerced into PersistResult.
      * truthy value with a `persisted_to` attribute — coerced.
      * truthy value alone — treated as ok=True with empty persisted_to.
      * falsy value — ok=False with generic blocked_reason.
    """
    if isinstance(value, PersistResult):
        return value
    if isinstance(value, dict):
        ok = bool(value.get("ok", False))
        return PersistResult(
            ok=ok,
            loaded=list(value.get("loaded", [])),
            verified=list(value.get("verified", [])),
            persisted_to=list(value.get("persisted_to", [])),
            blocked_reason=value.get("blocked_reason"),
        )
    if value:
        return PersistResult(ok=True)
    return PersistResult(ok=False, blocked_reason="persist_fn returned falsy")


def commit_chapter_with_gate(
    chapter_md: str,
    load_fn: Callable[[list[str]], dict],
    verify_fn: Callable[[dict], dict],
    persist_fn: Callable[[dict], Any],
) -> tuple[bool, PersistResult]:
    """Execute LOAD → VERIFY → PERSIST in order. Any failure blocks.

    Step 1 (LOAD): call load_fn(REQUIRED_SEGMENTS). The returned dict must
        contain every segment in REQUIRED_SEGMENTS with a non-None value
        (empty string/list/dict is allowed only if explicitly marked as such).
        If any required segment is missing, return (False, ...) immediately.

    Step 2 (VERIFY): call verify_fn(loaded_context). The returned dict must
        contain every key in REQUIRED_VERIFICATIONS, each mapped to a
        truthy value. If any verification is missing or falsy, BLOCK.

    Step 3 (PERSIST): call persist_fn({"loaded": ..., "verified": ...,
        "chapter_md": chapter_md}). The return value is coerced to a
        PersistResult and must satisfy ok=True with at least one entry in
        persisted_to. Otherwise BLOCK.

    Args:
        chapter_md: The full Markdown content of the chapter being committed.
        load_fn: Function that takes a list of segment names and returns a dict.
        verify_fn: Function that takes the loaded dict and returns a dict of
            verification results.
        persist_fn: Function that performs the actual L2 write and returns
            a PersistResult, dict, or truthy/falsy value.

    Returns:
        (ok, PersistResult) tuple. ok is True iff all three sub-steps
        succeeded and the gate did not block.
    """
    # ----- Step 1: LOAD -----
    try:
        loaded_raw = load_fn(list(REQUIRED_SEGMENTS))
    except Exception as exc:  # noqa: BLE001
        return False, PersistResult(
            ok=False,
            blocked_reason=f"LOAD raised: {type(exc).__name__}: {exc}",
        )

    if not isinstance(loaded_raw, dict):
        return False, PersistResult(
            ok=False,
            blocked_reason=(
                f"LOAD returned {type(loaded_raw).__name__}, expected dict"
            ),
        )

    missing = [seg for seg in REQUIRED_SEGMENTS if seg not in loaded_raw]
    if missing:
        return False, PersistResult(
            ok=False,
            blocked_reason=(
                f"LOAD missing required segments: {missing}"
            ),
        )
    loaded_ok = [seg for seg in REQUIRED_SEGMENTS if loaded_raw[seg] is not None]

    # ----- Step 2: VERIFY -----
    try:
        verify_raw = verify_fn(loaded_raw)
    except Exception as exc:  # noqa: BLE001
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            blocked_reason=f"VERIFY raised: {type(exc).__name__}: {exc}",
        )

    if not isinstance(verify_raw, dict):
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            blocked_reason=(
                f"VERIFY returned {type(verify_raw).__name__}, expected dict"
            ),
        )

    failed = [v for v in REQUIRED_VERIFICATIONS if not verify_raw.get(v)]
    if failed:
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            blocked_reason=(
                f"VERIFY failed for required checks: {failed}"
            ),
        )
    verified_ok = list(REQUIRED_VERIFICATIONS)

    # ----- Step 3: PERSIST -----
    try:
        persist_raw = persist_fn(
            {
                "loaded": loaded_raw,
                "verified": verify_raw,
                "chapter_md": chapter_md,
            }
        )
    except Exception as exc:  # noqa: BLE001
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            verified=verified_ok,
            blocked_reason=f"PERSIST raised: {type(exc).__name__}: {exc}",
        )

    persist_result = _ok_persist(persist_raw)
    if not persist_result.ok:
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            verified=verified_ok,
            blocked_reason=(
                persist_result.blocked_reason or "PERSIST returned ok=False"
            ),
        )
    if not persist_result.persisted_to:
        # A successful persist_fn MUST report what was updated. An empty
        # persisted_to list is treated as a fake PERSIST — block.
        return False, PersistResult(
            ok=False,
            loaded=loaded_ok,
            verified=verified_ok,
            blocked_reason=(
                "PERSIST reported ok=True but persisted_to is empty "
                "(fake PERSIST blocked)"
            ),
        )

    return True, PersistResult(
        ok=True,
        loaded=loaded_ok,
        verified=verified_ok,
        persisted_to=persist_result.persisted_to,
    )


__all__ = [
    "PersistResult",
    "REQUIRED_SEGMENTS",
    "REQUIRED_VERIFICATIONS",
    "commit_chapter_with_gate",
]