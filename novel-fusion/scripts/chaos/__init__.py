"""V2.7 subagent W — PostgreSQL production chaos testing + DR drill.

This package ships the chaos engineering harness for the V2.6 multi-region
PostgreSQL backend.  Three pillars:

* :mod:`.postgres_chaos` — orchestrates chaos scenarios (kill primary,
  network partition, disk fill, clock skew, duplicate writes, region
  total loss) against the V2.6 storage layer.

* :mod:`.rto_rpo`        — measures Recovery Time Objective (RTO),
  Recovery Point Objective (RPO), and post-recovery data consistency.

* :mod:`.run_chaos_drill` — the CLI runner that invokes a scenario
  end-to-end and writes a JSON report under ``~/.novel-fusion/chaos_reports/``.

The :class:`PostgresChaos` class is decorator-driven so each scenario
is a small standalone function.  Production drills (real Postgres +
real Patroni + real WAL) and CI runs (in-memory stub) share the same
scenario functions — the only thing that differs is the
:class:`PostgresChaos` ``mock`` flag.

All public surfaces are pure-Python / stdlib only — no asyncpg or
boto3 dependency so the chaos framework runs in CI on minimal installs.
"""
from __future__ import annotations

from .postgres_chaos import (
    ChaosResult,
    PostgresChaos,
    chaos_scenario,
    clock_skew,
    disk_fill_90pct,
    duplicate_writes,
    get_scenario,
    kill_primary_region,
    list_scenarios,
    network_partition,
    region_total_loss,
    slow_network,
)
from .rto_rpo import (
    RTORPOResult,
    measure_rpo,
    measure_rto,
    verify_data_consistency,
)

__all__ = [
    # postgres_chaos
    "ChaosResult",
    "PostgresChaos",
    "chaos_scenario",
    "get_scenario",
    "list_scenarios",
    "kill_primary_region",
    "network_partition",
    "disk_fill_90pct",
    "slow_network",
    "clock_skew",
    "duplicate_writes",
    "region_total_loss",
    # rto_rpo
    "RTORPOResult",
    "measure_rto",
    "measure_rpo",
    "verify_data_consistency",
]