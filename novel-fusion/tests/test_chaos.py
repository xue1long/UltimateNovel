"""V2.7 subagent W — chaos scenario tests (mock mode only).

Four scenarios exercised end-to-end against the in-memory stub:
* kill_primary_region
* network_partition
* duplicate_writes
* region_total_loss

Each scenario is invoked through ``PostgresChaos.run`` so the suite
covers the decorator + scenario registration path as well as the
scenario body.  Tests MUST NOT touch real Postgres.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# Allow ``pytest tests/test_chaos.py`` from project root.
_TESTS = Path(__file__).resolve().parent
_ROOT = _TESTS.parent
_SCRIPTS = _ROOT / "scripts"
for p in (str(_SCRIPTS), str(_TESTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402

from chaos import PostgresChaos  # noqa: E402
from chaos.postgres_chaos import (  # noqa: E402
    ChaosResult,
    list_scenarios,
)


@pytest.fixture
def chaos_obj() -> PostgresChaos:
    """A fresh mock-mode chaos harness per test."""
    return PostgresChaos(mock=True)


def test_chaos_kill_primary_region_triggers_secondary_failover(chaos_obj) -> None:
    """kill_primary_region: write against the dead primary fails,
    reads against the surviving secondary succeed.

    The V2.6 Path O.7 mitigation (R-WEB-V26-PG-001) reopens the pool
    against the new primary; the chaos scenario's ``secondary_ok``
    flag is the post-condition the test asserts on.
    """
    result = chaos_obj.run("kill_primary_region")
    assert isinstance(result, ChaosResult)
    assert result.scenario_name == "kill_primary_region"
    assert result.recovered is True
    assert result.data_loss is False
    assert result.metadata["primary_dead"] is True
    assert result.metadata["secondary_ok"] is True


def test_chaos_network_partition_during_write_queues_correctly(chaos_obj) -> None:
    """network_partition: reads fail over to the secondary; writes
    queue at the primary and replay on recovery (RPO ≤ duration_s).

    The V2.6 Path O.7 mitigation (R-WEB-V26-PG-002) keeps the WAL slot
    alive for ~30 minutes at 4GB ``wal_keep_size``.
    """
    result = chaos_obj.run("network_partition", duration_s=10.0)
    assert result.scenario_name == "network_partition"
    assert result.recovered is True
    assert result.data_loss is False
    assert result.metadata["read_failover"] is True
    assert result.metadata["writes_queued"] is True
    # The scenario records the bounded async-replication RPO.
    assert result.rpo_s == pytest.approx(10.0)


def test_chaos_duplicate_writes_last_write_wins(chaos_obj) -> None:
    """duplicate_writes: same ``version_vector`` from both regions →
    the higher ``version_vector`` wins (last-write-wins, V2.6 Path O.6).

    This is the canonical conflict-resolution contract from
    :func:`web_monolith.storage.replication.last_write_wins`.
    """
    result = chaos_obj.run("duplicate_writes")
    assert result.scenario_name == "duplicate_writes"
    assert result.recovered is True
    assert result.data_loss is False
    assert result.metadata["winner_version_vector"] == 6
    assert result.metadata["winner_body_md"] == "v6"


def test_chaos_region_total_loss_no_data_loss(chaos_obj) -> None:
    """region_total_loss: one region is fully unavailable; reads
    still succeed against the surviving regions (RPO=0).

    The V2.6 multi-region topology (Path O.1) keeps us-east-1 +
    eu-west-1 + ap-northeast-1 alive even when one is dark.
    """
    result = chaos_obj.run("region_total_loss")
    assert result.scenario_name == "region_total_loss"
    assert result.recovered is True
    assert result.data_loss is False
    assert result.metadata["reads_failover_ok"] is True
    surviving = result.metadata["surviving_regions"]
    assert "us-east-1" in surviving
    assert "eu-west-1" in surviving
    assert "ap-northeast-1" not in surviving  # the dead region


def test_chaos_list_scenarios_includes_all_seven() -> None:
    """Sanity check — the seven chaos scenarios are registered."""
    names = list_scenarios()
    expected = {
        "kill_primary_region",
        "network_partition",
        "disk_fill_90pct",
        "slow_network",
        "clock_skew",
        "duplicate_writes",
        "region_total_loss",
    }
    assert expected.issubset(set(names))


def test_chaos_runs_under_30s_wall_clock() -> None:
    """Mock CI suite stays under the 30s budget.

    Re-runs all four canonical scenarios in sequence; the wall-clock
    sum MUST stay under 30s so the CI job doesn't time out (test gate).
    """
    started = time.time()
    chaos_obj = PostgresChaos(mock=True)
    for name in (
        "kill_primary_region",
        "network_partition",
        "duplicate_writes",
        "region_total_loss",
    ):
        result = chaos_obj.run(name)
        assert result.recovered is True
    elapsed = time.time() - started
    assert elapsed < 30.0, f"chaos suite took {elapsed:.2f}s, exceeds 30s budget"