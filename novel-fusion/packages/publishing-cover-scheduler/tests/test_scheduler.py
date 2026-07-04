"""Tests for ``publishing_cover_scheduler.scheduler`` (V1.7 W8 — real APScheduler)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

# APScheduler is a required runtime dep for these tests — skip when missing.
apscheduler_bg = pytest.importorskip("apscheduler.schedulers.background")
BackgroundScheduler = apscheduler_bg.BackgroundScheduler

from publishing_cover_scheduler.scheduler import (  # noqa: E402
    PublishingScheduler,
    SchedulerConfig,
    load_config,
    schedule_daily,
)


# ---------------------------------------------------------------------------
# W1 contract — preserved
# ---------------------------------------------------------------------------


def test_load_config_defaults_when_file_missing(tmp_path: Path) -> None:
    """V1.7 #22 setup: missing YAML → defaults.

    ``hour_utc=0``, ``weekday="*"``, ``timezone="UTC"``.
    """
    missing = tmp_path / "does-not-exist.yaml"
    cfg = load_config(path=missing)
    assert cfg == {"hour_utc": 0, "weekday": "*", "timezone": "UTC"}


def test_load_config_overrides(tmp_path: Path) -> None:
    """When the YAML file is present, its values are honored."""
    cfg_file = tmp_path / "scheduler.yaml"
    cfg_file.write_text(
        "hour_utc: 3\nweekday: mon-fri\ntimezone: Asia/Shanghai\n",
        encoding="utf-8",
    )
    cfg = load_config(path=cfg_file)
    assert cfg == {"hour_utc": 3, "weekday": "mon-fri", "timezone": "Asia/Shanghai"}


def test_load_config_invalid_yaml_returns_defaults(tmp_path: Path) -> None:
    """Malformed YAML falls back to defaults (does not raise)."""
    cfg_file = tmp_path / "scheduler.yaml"
    cfg_file.write_text("hour_utc: [unterminated", encoding="utf-8")
    cfg = load_config(path=cfg_file)
    assert cfg == {"hour_utc": 0, "weekday": "*", "timezone": "UTC"}


def test_schedule_daily_registers_job() -> None:
    """``schedule_daily`` returns an APScheduler :class:`Job` with a next-run."""
    sched = BackgroundScheduler(timezone="UTC")
    sched.start()
    try:
        fired: list[int] = []

        def cb() -> None:
            fired.append(1)

        job = schedule_daily(7, cb, scheduler=sched, weekday="*", timezone="UTC")
        assert job is not None
        assert job.next_run_time is not None  # APScheduler computed it
    finally:
        sched.shutdown(wait=False)


def test_schedule_daily_rejects_invalid_hour() -> None:
    """``hour_utc`` must be in 0..23 — out-of-range raises ``ValueError``."""
    sched = BackgroundScheduler(timezone="UTC")
    sched.start()
    try:
        with pytest.raises(ValueError):
            schedule_daily(24, lambda: None, scheduler=sched)
        with pytest.raises(ValueError):
            schedule_daily(-1, lambda: None, scheduler=sched)
    finally:
        sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# W8-2: PublishingScheduler lifecycle
# ---------------------------------------------------------------------------


def test_scheduler_starts_and_stops_cleanly() -> None:
    """``PublishingScheduler.start()`` + ``shutdown(wait=True)`` is clean."""
    ps = PublishingScheduler(timezone="UTC")
    assert not ps.started
    ps.start()
    assert ps.started
    # ``start()`` should be idempotent.
    ps.start()
    assert ps.started
    # No jobs → next_run_time is None.
    assert ps.next_run_time() is None
    ps.shutdown(wait=True)
    assert not ps.started


def test_scheduler_starts_and_shuts_down_with_jobs() -> None:
    """Round-trip: start, register a job, query ``next_run_time``, shutdown."""
    ps = PublishingScheduler(timezone="UTC")
    ps.start()
    try:
        fired: list[int] = []

        def cb() -> None:
            fired.append(1)

        job = ps.schedule_daily(7, cb, weekday="*", timezone="UTC")
        assert job is not None
        assert job.next_run_time is not None
        # next_run_time on the wrapper is the min across jobs.
        nrt = ps.next_run_time()
        assert isinstance(nrt, datetime)
    finally:
        ps.shutdown(wait=True)
    # Shutdown may briefly leave the underlying scheduler in a non-running
    # state — what we care about is the flag flip.
    assert ps.started is False


def test_scheduler_next_run_time_matches_config() -> None:
    """``next_run_time`` returns a datetime that matches the cron config.

    Schedules a job at hour_utc=15 UTC and asserts the returned timestamp
    is 15:00 (UTC) on the next firing day — never earlier, never later.
    """
    ps = PublishingScheduler(timezone="UTC")
    ps.start()
    try:
        fired: list[int] = []
        ps.schedule_daily(15, lambda: fired.append(1))
        nrt = ps.next_run_time()
        assert nrt is not None
        # Convert to UTC for assertion (timezone-aware datetime).
        if nrt.tzinfo is not None:
            utc_nrt = nrt.astimezone(timezone.utc)
        else:
            utc_nrt = nrt.replace(tzinfo=timezone.utc)
        assert utc_nrt.hour == 15
        assert utc_nrt.minute == 0
        # Must be in the future.
        now = datetime.now(timezone.utc)
        assert nrt > now or (now - nrt).total_seconds() < 3600  # same-hour ok
    finally:
        ps.shutdown(wait=True)


def test_scheduler_load_config_validates_yaml(tmp_path: Path) -> None:
    """``PublishingScheduler.load_config`` validates YAML via pydantic.

    Valid config → returns the typed dict. Invalid config (out-of-range
    hour_utc) → falls back to defaults (load_config doesn't raise on
    validation failure by design).
    """
    # Valid YAML.
    cfg_file = tmp_path / "scheduler.yaml"
    cfg_file.write_text(
        "hour_utc: 9\nweekday: tue-thu\ntimezone: Europe/London\n",
        encoding="utf-8",
    )
    cfg = PublishingScheduler.load_config(path=cfg_file)
    assert cfg == {"hour_utc": 9, "weekday": "tue-thu", "timezone": "Europe/London"}

    # Out-of-range hour_utc → defaults (no raise).
    bad = tmp_path / "bad.yaml"
    bad.write_text("hour_utc: 99\n", encoding="utf-8")
    cfg_bad = PublishingScheduler.load_config(path=bad)
    assert cfg_bad["hour_utc"] == 0

    # Pydantic surface — the typed model also validates.
    sc = SchedulerConfig.model_validate({"hour_utc": 5, "weekday": "mon", "timezone": "UTC"})
    assert sc.hour_utc == 5
    assert sc.weekday == "mon"
