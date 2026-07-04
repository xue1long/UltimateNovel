"""V2.1-J quota checker tests — config load, under-limit pass, over-limit raise,
storage rollup from a stub L2 adapter."""
from __future__ import annotations

import pytest

from web_monolith.auth.quotas import (
    QuotaChecker,
    QuotaConfig,
    QuotaExceededError,
    QuotaResult,
)


# ---------------------------------------------------------------------------
# Config + YAML
# ---------------------------------------------------------------------------


def test_quota_default_config_loads() -> None:
    """QuotaConfig defaults to unlimited (-1) for every quota."""
    cfg = QuotaConfig()
    assert cfg.max_chapters == -1
    assert cfg.max_llm_calls_per_day == -1
    assert cfg.max_storage_bytes == -1
    assert cfg.max_published_runs_per_day == -1


def test_quota_checker_from_yaml_missing_file() -> None:
    """QuotaChecker.from_yaml falls back to defaults when the file is absent."""
    checker = QuotaChecker.from_yaml(path="/nonexistent/quotas.yaml")
    assert "default" in checker.configs
    result = checker.check_and_consume("any", "commit_chapter")
    assert result.ok is True
    assert result.limit == -1


def test_quota_check_passes_when_under_limit() -> None:
    """Under-limit consumption returns ok=True with remaining > 0."""
    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_chapters=10)},
    )
    result = checker.check_and_consume("proj-1", "commit_chapter")
    assert result.ok is True
    assert result.limit == 10
    assert result.remaining == 9


def test_quota_check_raises_when_exceeded() -> None:
    """Over-limit consumption raises QuotaExceededError (mapped to 429 by route)."""
    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_chapters=2)},
    )
    # Two consumes succeed; the third raises.
    checker.check_and_consume("proj-1", "commit_chapter")
    checker.check_and_consume("proj-1", "commit_chapter")
    with pytest.raises(QuotaExceededError) as exc_info:
        checker.check_and_consume("proj-1", "commit_chapter")
    err = exc_info.value
    assert err.action == "commit_chapter"
    assert err.project_id == "proj-1"
    assert err.result.limit == 2
    assert err.result.remaining == 0
    # to_http produces the 429 body the route will serialise.
    body = err.to_http()
    assert body["quota"] == "max_chapters"
    assert body["limit"] == 2


def test_quota_check_passes_with_unlimited_quota() -> None:
    """A quota of -1 (unlimited) records usage but never raises."""
    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_llm_calls_per_day=-1)},
    )
    for _ in range(100):
        result = checker.check_and_consume("proj-1", "invoke_llm")
        assert result.ok is True
        assert result.limit == -1


def test_quota_storage_rolls_up_from_l2_adapter() -> None:
    """store_bytes quota consults the L2 adapter's on-disk size."""
    class _StubAdapter:
        PROJECTS_ROOT = None

        def get_state(self, project_id: str) -> dict:
            # 100 bytes of "string state" → rolls up to 100.
            return {"title": "x" * 100}

    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_storage_bytes=50)},
        l2_adapter=_StubAdapter(),
    )
    with pytest.raises(QuotaExceededError) as exc_info:
        checker.check_and_consume("proj-1", "store_bytes")
    assert exc_info.value.result.limit == 50
    assert exc_info.value.action == "store_bytes"


def test_quota_storage_under_limit_passes() -> None:
    """store_bytes under the configured cap returns ok=True."""

    class _StubAdapter:
        PROJECTS_ROOT = None

        def get_state(self, project_id: str) -> dict:
            return {"title": "short"}

    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_storage_bytes=1_000_000)},
        l2_adapter=_StubAdapter(),
    )
    result = checker.check_and_consume("proj-1", "store_bytes")
    assert result.ok is True
    assert result.quota == "max_storage_bytes"


def test_quota_emits_audit_on_exceeded(tmp_path) -> None:
    """A QuotaExceededError triggers a QUOTA_EXCEEDED audit row when given an emitter."""
    from web_monolith.audit.emitter import AuditEmitter
    from web_monolith.audit.models import AuditAction
    from web_monolith.audit.store import AuditStore

    store = AuditStore(db_path=tmp_path / "q.db")
    emitter = AuditEmitter(store=store)
    checker = QuotaChecker(
        configs={"default": QuotaConfig(max_chapters=1)},
        audit_emitter=emitter,
    )
    checker.check_and_consume("proj-1", "commit_chapter")
    with pytest.raises(QuotaExceededError):
        checker.check_and_consume(
            "proj-1",
            "commit_chapter",
            actor_id="alice",
            actor_email="alice@example.com",
        )
    rows = store.list_for_user("alice")
    quota_events = [r for r in rows if r.action == AuditAction.QUOTA_EXCEEDED]
    assert len(quota_events) == 1
    assert quota_events[0].project_id == "proj-1"