"""APScheduler-driven daily publishing scheduler (V1.7 #22).

W8 ships the full production implementation:

* :class:`PublishingScheduler` — wraps an APScheduler
  :class:`~apscheduler.schedulers.background.BackgroundScheduler` so callers
  can hold a long-lived instance, :meth:`start` / :meth:`shutdown` it, and
  query :meth:`next_run_time` for status displays.
* :func:`schedule_daily` — module-level convenience that mirrors the W1
  signature: schedules *callback* to fire at *hour_utc* in *timezone*.
* :func:`load_config` — reads ``~/.novel-fusion/scheduler.yaml`` (pydantic
  validated, default-on-failure).
* :func:`main` — console entry point registered as
  ``novel-fusion-scheduler`` in :file:`pyproject.toml`; blocks until SIGINT.

Why APScheduler (not cron parsing)?
-----------------------------------
APScheduler handles DST, timezones, and missed-job catch-up out of the box.
Custom cron parsing is brittle (Feb 29, leap seconds, TZ database updates).
Per ADR-0023 §5, the scheduler backend is fixed to APScheduler.

Cron config schema
------------------
``~/.novel-fusion/scheduler.yaml``::

    hour_utc: 3            # 0-23 (default 0)
    weekday:  "*"          # cron weekday pattern (default "*")
    timezone: "UTC"        # IANA TZ name (default "UTC")

Validation is delegated to a small :class:`SchedulerConfig` pydantic model so
we get free type coercion + friendly errors.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml
from pydantic import BaseModel, Field, ValidationError

# APScheduler imports are kept lazy so this module remains importable in
# environments where apscheduler is not installed (e.g. CI subset runs,
# apscheduler missing on PyPI mirror). W8 still uses APScheduler at runtime
# — every public API exposes the underlying ``_bg`` handle; the imports
# happen on first call. ``apscheduler>=3.10`` is declared in pyproject.toml.
_APSCHEDULER_BG: Any = None
_APSCHEDULER_BASE: Any = None
_APSCHEDULER_CRON: Any = None


def _apscheduler_modules() -> tuple[Any, Any, Any]:
    """Lazy import of APScheduler modules. Raises ``ImportError`` on miss.

    Importing at call-time (instead of module load time) means the YAML
    config loader + :class:`SchedulerConfig` validators stay usable even
    in environments where APScheduler isn't installed.
    """
    global _APSCHEDULER_BG, _APSCHEDULER_BASE, _APSCHEDULER_CRON
    if _APSCHEDULER_BG is None:
        from apscheduler.schedulers import background as _bg
        from apscheduler.schedulers import base as _base
        from apscheduler.triggers import cron as _cron

        _APSCHEDULER_BG = _bg
        _APSCHEDULER_BASE = _base
        _APSCHEDULER_CRON = _cron
    return _APSCHEDULER_BG, _APSCHEDULER_BASE, _APSCHEDULER_CRON


__all__ = [
    "SchedulerConfig",
    "load_config",
    "schedule_daily",
    "PublishingScheduler",
    "main",
]


_CONFIG_PATH = Path.home() / ".novel-fusion" / "scheduler.yaml"


class SchedulerConfig(BaseModel):
    """Validated scheduler configuration.

    ``weekday`` accepts a cron-style string ("*", "mon", "0-4", etc.) — full
    validation happens at trigger-construction time in :func:`schedule_daily`.
    """

    hour_utc: int = Field(default=0, ge=0, le=23)
    weekday: str = Field(default="*", min_length=1, max_length=32)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)


def load_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load and validate the scheduler YAML config.

    Returns a plain ``dict`` so callers (CLI, library consumers, tests) all
    get the same shape. The dict round-trips cleanly to :class:`SchedulerConfig`.

    Falls back to :class:`SchedulerConfig` defaults when:

    * The file is missing.
    * The file is empty.
    * YAML parsing fails.
    * Pydantic validation fails.

    Any of those failure modes yields ``{"hour_utc": 0, "weekday": "*",
    "timezone": "UTC"}`` and does not raise — the scheduler must always be
    runnable in absence of an explicit config.
    """
    cfg_path = Path(path) if path is not None else _CONFIG_PATH

    if not cfg_path.is_file():
        return SchedulerConfig().model_dump()

    try:
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return SchedulerConfig().model_dump()

    if not isinstance(raw, dict):
        return SchedulerConfig().model_dump()

    try:
        cfg = SchedulerConfig.model_validate(raw)
    except ValidationError:
        return SchedulerConfig().model_dump()

    return cfg.model_dump()


class PublishingScheduler:
    """Convenience wrapper around :class:`apscheduler.schedulers.background.BackgroundScheduler`.

    Holds the underlying scheduler (one per :class:`PublishingScheduler`
    instance) and exposes a small surface for the daily cron:

    * :meth:`start` / :meth:`shutdown` — life-cycle.
    * :meth:`schedule_daily` — register a cron job.
    * :meth:`next_run_time` — for /healthz / status displays.
    * :meth:`load_config` — class-level helper to read YAML into a dict.

    Use this class when you need an explicit lifetime (e.g. daemonised
    service, integration tests); use :func:`schedule_daily` directly for
    one-shot scheduling from a script.
    """

    def __init__(self, *, timezone: str = "UTC") -> None:
        _bg, _base, _cron = _apscheduler_modules()
        self.timezone = timezone
        self._scheduler: Any = _bg.BackgroundScheduler(timezone=timezone)
        self._started: bool = False

    @property
    def raw(self) -> Any:
        """The underlying APScheduler :class:`BackgroundScheduler`."""
        return self._scheduler

    @property
    def started(self) -> bool:
        return self._started

    # ---- lifecycle --------------------------------------------------------

    def start(self) -> None:
        """Start the underlying APScheduler thread.

        Idempotent — repeated calls are safe (APScheduler logs a warning
        on the second call; we keep ``started`` strictly as a flag for our
        own helpers).
        """
        if not self._started:
            self._scheduler.start()
            self._started = True

    def shutdown(self, wait: bool = True) -> None:
        """Shut down the scheduler (blocks on in-flight jobs when *wait*)."""
        if self._started:
            self._scheduler.shutdown(wait=wait)
            self._started = False

    # ---- scheduling -------------------------------------------------------

    def schedule_daily(
        self,
        hour_utc: int,
        callback: Callable[..., Any],
        *,
        weekday: str = "*",
        timezone: str | None = None,
    ) -> Any:
        """Schedule *callback* to fire once per day at *hour_utc*."""
        tz = timezone or self.timezone
        return schedule_daily(
            hour_utc,
            callback,
            scheduler=self._scheduler,
            weekday=weekday,
            timezone=tz,
        )

    # ---- introspection ---------------------------------------------------

    def next_run_time(self) -> datetime | None:
        """Return the next scheduled fire time across all jobs, or ``None``.

        Useful for ``/healthz`` / status displays; returns ``None`` when
        no jobs are registered (or all are paused).
        """
        next_runs = [
            job.next_run_time
            for job in self._scheduler.get_jobs()
            if job.next_run_time is not None
        ]
        return min(next_runs) if next_runs else None

    # ---- class-level helpers ---------------------------------------------

    @classmethod
    def load_config(cls, path: Path | str | None = None) -> dict[str, Any]:
        """Read ``~/.novel-fusion/scheduler.yaml`` (or *path*) into a dict."""
        return load_config(path)


def schedule_daily(
    hour_utc: int,
    callback: Callable[..., Any],
    *,
    scheduler: Any | None = None,
    weekday: str = "*",
    timezone: str = "UTC",
) -> Any:
    """Schedule *callback* to fire daily at *hour_utc*.

    Parameters
    ----------
    hour_utc:
        Hour of day, 0-23, UTC by default.
    callback:
        Zero-arg callable invoked each fire.
    scheduler:
        Optional pre-configured APScheduler :class:`BackgroundScheduler`.
        When ``None`` (the common case from :func:`main`), a fresh scheduler
        is created and started.
    weekday:
        Cron weekday pattern (default ``"*"`` = every day).
    timezone:
        IANA timezone name (default ``"UTC"``).

    Returns
    -------
    apscheduler.job.Job
        The scheduled job. Caller may ``job.remove()`` to cancel.
    """
    if not 0 <= int(hour_utc) <= 23:
        raise ValueError(f"hour_utc must be in [0, 23]; got {hour_utc!r}")

    _bg, _base, _cron = _apscheduler_modules()

    owns_scheduler = scheduler is None
    if owns_scheduler:
        scheduler = _bg.BackgroundScheduler(timezone=timezone)
        scheduler.start()

    trigger = _cron.CronTrigger(hour=hour_utc, day_of_week=weekday, timezone=timezone)
    job = scheduler.add_job(callback, trigger=trigger, replace_existing=True)

    # V1.8 / ADR-0024 §6 — emit ``scheduler-tick`` once at registration
    # time so the editorial dashboard shows the next scheduled run.
    # Lazy import + broad except so a missing web_monolith never breaks
    # scheduling.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "scheduler-tick",
            project_id="*",
            chapter_id="*",
            payload={
                "job_id": getattr(job, "id", None),
                "next_run": (
                    job.next_run_time.isoformat()
                    if getattr(job, "next_run_time", None) is not None
                    else None
                ),
                "hour_utc": hour_utc,
                "weekday": weekday,
                "timezone": timezone,
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return job


def main() -> int:
    """Console entry: load config, schedule callback, run forever.

    Registered as ``novel-fusion-scheduler`` in :file:`pyproject.toml`.

    The callback is a thin wrapper around :func:`daily_commit.commit_one_chapter`
    using the V1.6 L3 commit gate.
    """
    cfg = load_config()
    print(
        f"[scheduler] config: hour_utc={cfg['hour_utc']} "
        f"weekday={cfg['weekday']} timezone={cfg['timezone']}",
        file=sys.stderr,
    )

    def _on_fire() -> None:
        # W8: dispatch to the L3 commit gate via the daily_commit helper.
        # Local import keeps this module importable in environments where
        # workflow-engine is not on PYTHONPATH.
        try:
            from .daily_commit import commit_one_chapter
        except ImportError:
            from publishing_cover_scheduler.daily_commit import commit_one_chapter
        print("[scheduler] tick — invoking L3 commit gate", file=sys.stderr)
        try:
            commit_one_chapter(Path.cwd(), chapter_id="daily")
        except Exception as exc:  # noqa: BLE001 — top-of-loop guard
            print(f"[scheduler] commit failed: {exc}", file=sys.stderr)

    _bg, _base, _cron = _apscheduler_modules()
    sched = _bg.BackgroundScheduler(timezone=cfg["timezone"])
    sched.start()
    job = schedule_daily(
        cfg["hour_utc"],
        _on_fire,
        scheduler=sched,
        weekday=cfg["weekday"],
        timezone=cfg["timezone"],
    )
    print(
        f"[scheduler] scheduled job id={job.id} next_run={job.next_run_time}",
        file=sys.stderr,
    )
    try:
        # Block forever; SIGINT/SIGTERM handled by APScheduler shutdown.
        import signal

        stop = sched._event  # noqa: SLF001 — internal but stable across 3.10/3.11/4.x
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        sched.shutdown(wait=False)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
