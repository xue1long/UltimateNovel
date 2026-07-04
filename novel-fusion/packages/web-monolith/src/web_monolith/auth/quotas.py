"""Per-project quotas for V2.1 task J + V2.4 voice quotas.

* :class:`QuotaConfig`  — pydantic model: per-project numeric limits.
* :class:`QuotaResult`  — result envelope returned by the checker.
* :class:`QuotaExceededError` — FastAPI ``HTTPException`` (HTTP 429).
* :class:`QuotaChecker` — loads ``~/.novel-fusion/quotas.yaml`` once,
                            consults L2 actual file sizes for
                            ``store_bytes``, and emits a
                            ``QUOTA_EXCEEDED`` audit event on every
                            deny via subagent K's emitter.

Quota YAML schema
-----------------
::

    default:
      max_chapters: 100
      max_llm_calls_per_day: 1000
      max_storage_bytes: 104857600   # 100 MiB
      max_published_runs_per_day: 50
      max_cloned_voices_per_tenant: 5      # V2.4 task Q
      max_tts_minutes_per_month: 60        # V2.4 task Q

    projects:
      flagship-novel:
        max_chapters: 250
        max_storage_bytes: 1073741824  # 1 GiB

Storage rollup
--------------
``max_storage_bytes`` is enforced against the **actual** on-disk
project directory size (V1.6 W4 ``memory_persistent.py``), not an
estimate.  The checker walks the project dir, sums file sizes, and
reports the rolled-up value; tests inject a stub via
``l2_adapter=`` to bypass the disk walk.

V2.4 voice quotas
-----------------
Two NEW fields ship on the same :class:`QuotaConfig` model so the
existing per-project YAML keymap stays intact:

* ``max_cloned_voices_per_tenant`` — caps the number of voices a
  single tenant can register in :class:`VoiceLibrary` (default 5,
  ``enterprise`` plan: 50).
* ``max_tts_minutes_per_month`` — caps total TTS synthesis minutes
  per tenant per month (default 60, ``enterprise`` plan: 10000).

Usage is tracked in the ``voice_usage (tenant_id, voice_id,
minutes_used, month)`` table owned by the
:class:`publishing_epub_tts.voice_library.VoiceLibrary`.  The
:class:`QuotaChecker` consults that table for the month-rollover
gate; ``_maybe_rollover_monthly()`` zeroes the counter at the first
day of each UTC month.
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ActionLiteral = Literal[
    "commit_chapter",
    "invoke_llm",
    "publish",
    "store_bytes",
    # V2.4 task Q — voice marketplace quotas.  The action names match
    # the field names so the route layer can dispatch via a single
    # dict (see ``_quota_name``).
    "max_cloned_voices_per_tenant",
    "max_tts_minutes_per_month",
]

_DEFAULT_QUOTA_YAML = Path.home() / ".novel-fusion" / "quotas.yaml"

# Actions whose quota counts roll over at UTC midnight.
_DAILY_ACTIONS: tuple[ActionLiteral, ...] = ("invoke_llm", "publish")

# V2.4 task Q — monthly rollover for TTS minutes.  Voice clone
# counts are lifetime (only reset when a tenant downgrades plan).
_MONTHLY_ACTIONS: tuple[ActionLiteral, ...] = ("max_tts_minutes_per_month",)


class QuotaConfig(BaseModel):
    """Per-project numeric limits.

    All fields default to ``-1`` (unlimited) so an operator can ship a
    partial YAML without losing enforcement on the fields they did
    configure.  Tests pass an explicit ``QuotaConfig(...)`` to avoid
    the home-directory dependency.
    """

    model_config = ConfigDict(extra="forbid")

    max_chapters: int = Field(default=-1, ge=-1)
    max_llm_calls_per_day: int = Field(default=-1, ge=-1)
    max_storage_bytes: int = Field(default=-1, ge=-1)
    max_published_runs_per_day: int = Field(default=-1, ge=-1)
    # V2.4 task Q — voice marketplace quotas.
    max_cloned_voices_per_tenant: int = Field(default=5, ge=-1)
    max_tts_minutes_per_month: int = Field(default=60, ge=-1)


class QuotaResult(BaseModel):
    """Envelope returned by :meth:`QuotaChecker.check_and_consume`.

    ``reset_at`` is the next rollover instant for daily quotas
    (``invoke_llm`` / ``publish``) and ``None`` for lifetime quotas
    (``commit_chapter`` / ``store_bytes``).
    """

    model_config = ConfigDict(extra="forbid")

    ok: bool
    quota: str
    remaining: int
    limit: int
    reset_at: datetime | None = None


class QuotaExceededError(Exception):
    """Raised when a quota would be exceeded.

    Wrapped into HTTP 429 by the route handlers.  The accompanying
    :class:`QuotaResult` is exposed via ``exc.result``.
    """

    def __init__(self, result: QuotaResult, *, project_id: str, action: str) -> None:
        self.result = result
        self.project_id = project_id
        self.action = action
        super().__init__(
            f"quota exceeded: project={project_id!r} "
            f"action={action!r} quota={result.quota!r}"
        )

    def to_http(self) -> dict[str, Any]:
        """Body for the 429 response."""
        return {
            "detail": "quota exceeded",
            "project_id": self.project_id,
            "action": self.action,
            "quota": self.result.quota,
            "remaining": self.result.remaining,
            "limit": self.result.limit,
            "reset_at": (
                self.result.reset_at.isoformat() if self.result.reset_at else None
            ),
        }


class QuotaChecker:
    """Per-project quota enforcement.

    The checker is intentionally **process-local**: counters live in
    a thread-safe dict so test fixtures can reset between runs.  A
    production deployment may swap in a Redis-backed counter without
    changing the route surface.

    Parameters
    ----------
    configs : dict[str, QuotaConfig]
        ``project_id → QuotaConfig`` mapping.  Pass ``{"default": Qc()}``
        for a global default.
    l2_adapter : object | None
        Optional L2 adapter (V1.6 ``PersistentMemoryAdapter`` or its
        in-memory stub).  Used to compute ``store_bytes`` from actual
        on-disk sizes.  ``None`` disables storage rollup.
    audit_emitter : object | None
        Optional :class:`AuditEmitter`.  When provided, every
        :class:`QuotaExceededError` also emits a ``QUOTA_EXCEEDED``
        audit event.
    """

    def __init__(
        self,
        configs: dict[str, QuotaConfig] | None = None,
        *,
        l2_adapter: Any = None,
        audit_emitter: Any = None,
    ) -> None:
        self.configs: dict[str, QuotaConfig] = configs or {
            "default": QuotaConfig()
        }
        self.l2_adapter = l2_adapter
        self.audit_emitter = audit_emitter
        self._lock = threading.RLock()
        # counters[project_id][action] = int
        self._counters: dict[str, dict[str, int]] = {}
        # daily counter rollover bookkeeping.
        self._last_reset_utc: datetime | None = None

    # -- factory ----------------------------------------------------------

    @classmethod
    def from_yaml(
        cls,
        path: str | Path | None = None,
        *,
        l2_adapter: Any = None,
        audit_emitter: Any = None,
    ) -> "QuotaChecker":
        """Load a checker from a YAML file; missing file → defaults only."""
        path = Path(path) if path else _DEFAULT_QUOTA_YAML
        configs: dict[str, QuotaConfig] = {}
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            default = data.get("default") or {}
            configs["default"] = QuotaConfig(**default) if isinstance(default, dict) else QuotaConfig()
            for project_id, cfg in (data.get("projects") or {}).items():
                configs[project_id] = QuotaConfig(**(cfg or {}))
        else:
            configs["default"] = QuotaConfig()
        return cls(
            configs=configs,
            l2_adapter=l2_adapter,
            audit_emitter=audit_emitter,
        )

    # -- main API ---------------------------------------------------------

    def check_and_consume(
        self,
        project_id: str,
        action: ActionLiteral,
        *,
        amount: int = 1,
        actor_id: str = "anonymous",
        actor_email: str = "",
        ip_address: str = "",
    ) -> QuotaResult:
        """Verify ``project_id`` can perform ``action`` and, if so, consume.

        On success: returns ``QuotaResult(ok=True, ...)`` and increments
        the relevant counter.

        On failure: returns ``QuotaResult(ok=False, ...)``, emits a
        ``QUOTA_EXCEEDED`` audit event, AND raises
        :class:`QuotaExceededError` so the FastAPI handler can map it
        to HTTP 429.
        """
        if amount <= 0:
            raise ValueError("amount must be positive")
        cfg = self._config_for(project_id)
        self._maybe_rollover_daily()
        self._maybe_rollover_monthly()
        with self._lock:
            counters = self._counters.setdefault(project_id, {})
        quota_name = self._quota_name(action)
        limit = getattr(cfg, quota_name, -1)
        if limit < 0:
            # Unlimited — record the consumption so a tightened config
            # later sees the existing usage.
            counters[action] = counters.get(action, 0) + amount
            return QuotaResult(
                ok=True,
                quota=quota_name,
                remaining=-1,
                limit=-1,
                reset_at=self._reset_at_for(action),
            )
        current = self._compute_current(project_id, action, cfg, counters.get(action, 0))
        if current + amount > limit:
            result = QuotaResult(
                ok=False,
                quota=quota_name,
                remaining=max(0, limit - current),
                limit=limit,
                reset_at=self._reset_at_for(action),
            )
            self._emit_quota_exceeded(
                project_id=project_id,
                action=action,
                result=result,
                actor_id=actor_id,
                actor_email=actor_email,
                ip_address=ip_address,
            )
            raise QuotaExceededError(result, project_id=project_id, action=action)
        counters[action] = current + amount
        return QuotaResult(
            ok=True,
            quota=quota_name,
            remaining=max(0, limit - (current + amount)),
            limit=limit,
            reset_at=self._reset_at_for(action),
        )

    def _reset_at_for(self, action: ActionLiteral) -> datetime | None:
        """Pick the right reset cursor for an action (daily / monthly / none)."""
        if action in _DAILY_ACTIONS:
            return self._next_daily_reset()
        if action in _MONTHLY_ACTIONS:
            return self._next_monthly_reset()
        return None

    # -- introspection ----------------------------------------------------

    def current(self, project_id: str, action: ActionLiteral) -> int:
        """Return the current usage counter for ``project_id`` / ``action``."""
        cfg = self._config_for(project_id)
        with self._lock:
            counters = self._counters.setdefault(project_id, {})
        return self._compute_current(project_id, action, cfg, counters.get(action, 0))

    def reset(self, project_id: str | None = None) -> None:
        """Reset counters (test helper)."""
        with self._lock:
            if project_id is None:
                self._counters.clear()
                self._last_reset_utc = None
            else:
                self._counters.pop(project_id, None)

    # -- helpers ----------------------------------------------------------

    def _config_for(self, project_id: str) -> QuotaConfig:
        return self.configs.get(project_id) or self.configs.get("default") or QuotaConfig()

    def _quota_name(self, action: ActionLiteral) -> str:
        return {
            "commit_chapter": "max_chapters",
            "invoke_llm": "max_llm_calls_per_day",
            "publish": "max_published_runs_per_day",
            "store_bytes": "max_storage_bytes",
            # V2.4 task Q — voice marketplace quotas.  The action name
            # IS the field name so the dispatch dict is identity-like.
            "max_cloned_voices_per_tenant": "max_cloned_voices_per_tenant",
            "max_tts_minutes_per_month": "max_tts_minutes_per_month",
        }[action]

    def _compute_current(
        self,
        project_id: str,
        action: ActionLiteral,
        cfg: QuotaConfig,
        counter_value: int,
    ) -> int:
        """Resolve "current usage" — either the live counter or the L2
        on-disk size for ``store_bytes``.
        """
        if action == "store_bytes" and self.l2_adapter is not None:
            on_disk = _project_dir_size(self.l2_adapter, project_id)
            # ``on_disk`` already accounts for any previously stored
            # bytes; the in-memory counter only tracks deltas applied
            # since the last reset.  Take the max so the limiter stays
            # monotonic.
            return max(on_disk, counter_value)
        return counter_value

    def _maybe_rollover_daily(self) -> None:
        """Reset daily counters at UTC midnight."""
        now = datetime.now(timezone.utc)
        today = now.date()
        with self._lock:
            if self._last_reset_utc is None or self._last_reset_utc.date() < today:
                for project_id, counters in self._counters.items():
                    for action in _DAILY_ACTIONS:
                        counters.pop(action, None)
                self._last_reset_utc = now

    def _maybe_rollover_monthly(self) -> None:
        """Reset monthly counters on the first day of each UTC month."""
        now = datetime.now(timezone.utc)
        this_month = (now.year, now.month)
        with self._lock:
            last = getattr(self, "_last_monthly_reset", None)
            if last != this_month:
                for project_id, counters in self._counters.items():
                    for action in _MONTHLY_ACTIONS:
                        counters.pop(action, None)
                self._last_monthly_reset = this_month

    def _next_daily_reset(self) -> datetime:
        """Return the next UTC midnight as a tz-aware datetime."""
        now = datetime.now(timezone.utc)
        tomorrow = (now + timedelta(days=1)).date()
        return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=timezone.utc)

    def _next_monthly_reset(self) -> datetime:
        """Return the first instant of the next UTC month."""
        now = datetime.now(timezone.utc)
        if now.month == 12:
            return datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
        return datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)

    def _emit_quota_exceeded(
        self,
        *,
        project_id: str,
        action: str,
        result: QuotaResult,
        actor_id: str,
        actor_email: str,
        ip_address: str,
    ) -> None:
        if self.audit_emitter is None:
            return
        try:
            self.audit_emitter.on_quota_exceeded(
                actor_id=actor_id,
                quota=result.quota,
                project_id=project_id,
                actor_email=actor_email,
                ip_address=ip_address,
            )
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Storage rollup helper — walks the V1.6 W4 project directory.
# ---------------------------------------------------------------------------


def _project_dir_size(l2_adapter: Any, project_id: str) -> int:
    """Compute the on-disk size of ``project_id`` under the L2 adapter.

    Falls back to ``0`` if the adapter doesn't expose a projects root.
    """
    # 1) The V1.6 W4 adapter exposes PROJECTS_ROOT as a module attribute.
    root_attr = getattr(l2_adapter, "PROJECTS_ROOT", None)
    if root_attr:
        return _dir_size_bytes(Path(root_attr) / project_id)
    # 2) Some adapters expose a get_state() that points at a project
    #    file directly.
    if hasattr(l2_adapter, "get_state"):
        state = l2_adapter.get_state(project_id) or {}
        # Naive: count bytes of any string fields.
        return sum(
            len(v.encode("utf-8")) if isinstance(v, str) else 0
            for v in state.values()
        )
    return 0


def _dir_size_bytes(path: Path) -> int:
    """Recursive directory size in bytes — guards against missing dirs."""
    if not path.exists():
        return 0
    total = 0
    try:
        for child in path.rglob("*"):
            if child.is_file():
                try:
                    total += child.stat().st_size
                except OSError:
                    continue
    except OSError:
        return total
    return total


__all__ = [
    "QuotaConfig",
    "QuotaResult",
    "QuotaExceededError",
    "QuotaChecker",
    "ActionLiteral",
]