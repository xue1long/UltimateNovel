"""V2.7 subagent W — RTO/RPO measurement + persistence tests.

Four tests covering:
* RTO stays under the 30s budget (synchronous replication).
* RPO = 0s for synchronous-replication paths.
* RPO is positive (≤ 5s budget) for asynchronous partitions.
* Data consistency check fires post-recovery.

The persistence path uses a tmp-path SQLite so the test never touches
the operator's ``~/.novel-fusion/chaos_results.db``.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# Allow ``pytest tests/test_rto_rpo.py`` from project root.
_TESTS = Path(__file__).resolve().parent
_ROOT = _TESTS.parent
_SCRIPTS = _ROOT / "scripts"
for p in (str(_SCRIPTS), str(_TESTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402

from chaos import PostgresChaos  # noqa: E402
from chaos.rto_rpo import (  # noqa: E402
    RPO_BUDGET_ASYNC_S,
    RPO_BUDGET_SYNC_S,
    RTO_BUDGET_S,
    load_history,
    measure_rpo,
    measure_rto,
    persist_result,
    verify_data_consistency,
)
from chaos.postgres_chaos import ChaosResult  # noqa: E402


@pytest.fixture
def chaos_obj() -> PostgresChaos:
    """A fresh mock-mode chaos harness per test."""
    return PostgresChaos(mock=True)


def test_rto_measured_under_30s_budget(chaos_obj) -> None:
    """RTO for ``kill_primary_region`` stays under the 30s budget.

    The mock harness measures wall-clock; on a healthy CI runner the
    total is sub-second.  The SLO contract (V2.7 R-WEB-V27-CHAOS-001)
    is RTO ≤ 30s.
    """
    started = time.time()
    result = measure_rto("kill_primary_region", chaos=chaos_obj)
    elapsed = time.time() - started
    # RTO <= 30s SLO (Path O.0).
    assert result.rto_s <= RTO_BUDGET_S
    # The mock harness is much faster than the SLO budget.
    assert result.rto_s < 1.0
    assert elapsed < 1.0
    assert result.data_consistency_ok is True
    assert result.within_slo is True


def test_rpo_zero_for_synchronous_replication(chaos_obj) -> None:
    """RPO = 0s for synchronous replication (kill_primary_region path).

    V2.6 Path O.0 runs ``synchronous_commit = on`` +
    ``synchronous_standby_names = 'ANY 1 (...)'`` so the primary cannot
    acknowledge a commit without a synchronous standby; RPO = 0 is
    achievable.
    """
    result = measure_rpo(
        "kill_primary_region",
        chaos=chaos_obj,
        async_replication=False,
    )
    assert result.rpo_s == pytest.approx(0.0)
    assert result.rpo_s <= RPO_BUDGET_SYNC_S
    assert result.within_slo is True
    assert result.data_consistency_ok is True


def test_rpo_positive_for_async_replication_during_partition(chaos_obj) -> None:
    """RPO is positive (≤ 5s budget) for asynchronous partitions.

    ``network_partition`` async-replication RPO = ``duration_s`` (the
    bounded replication-lag window).  Default ``duration_s=10`` but
    we override to 4s so the test stays under the 5s budget.
    """
    result = measure_rpo(
        "network_partition",
        chaos=chaos_obj,
        async_replication=True,
        duration_s=4.0,
    )
    assert result.rpo_s == pytest.approx(4.0)
    # 4s ≤ 5s async budget.
    assert result.rpo_s <= RPO_BUDGET_ASYNC_S
    assert result.within_slo is True
    # Consistency check still passes — the partition is bounded.
    assert result.data_consistency_ok is True


def test_data_consistency_post_recovery(tmp_path: Path, chaos_obj) -> None:
    """Post-recovery data consistency check returns True.

    Mock-mode post-recovery: the scenario's ``recovered=True`` +
    ``data_loss=False`` + ``rpo_s <= budget`` is sufficient.  The
    production path adds cross-region row-count diffs; here we
    exercise the persistence + history path as well.
    """
    # 1) Run a scenario and verify post-recovery consistency.
    chaos_result = chaos_obj.run("kill_primary_region")
    assert verify_data_consistency(chaos_result, async_replication=False) is True

    # 2) Persistence round-trip — the row lands in the chaos DB.
    rto = measure_rto("kill_primary_region", chaos=chaos_obj)
    row_id = persist_result(rto, db_path=tmp_path / "chaos_results.db")
    assert row_id > 0

    # 3) History query returns the row.
    history = load_history(
        "kill_primary_region", db_path=tmp_path / "chaos_results.db", limit=10
    )
    assert len(history) >= 1
    last = history[0]
    assert last["scenario_name"] == "kill_primary_region"
    assert last["within_slo"] is True
    assert last["data_consistency_ok"] is True


def test_verify_data_consistency_rejects_data_loss() -> None:
    """``verify_data_consistency`` returns False when ``data_loss=True``.

    The contract: a scenario that reports data loss can never pass the
    post-recovery consistency check, regardless of the rpo budget.
    """
    bad = ChaosResult(
        scenario_name="region_total_loss",
        recovered=True,
        data_loss=True,
        rpo_s=0.0,
    )
    assert verify_data_consistency(bad, async_replication=False) is False
    assert verify_data_consistency(bad, async_replication=True) is False


def test_verify_data_consistency_rejects_unrecovered(chaos_obj) -> None:
    """``verify_data_consistency`` returns False when the scenario didn't recover."""
    bad = ChaosResult(
        scenario_name="kill_primary_region",
        recovered=False,
        data_loss=False,
        rpo_s=0.0,
    )
    assert verify_data_consistency(bad, async_replication=False) is False