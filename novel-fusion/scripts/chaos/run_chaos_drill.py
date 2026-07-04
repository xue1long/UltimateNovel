#!/usr/bin/env python3
"""V2.7 subagent W — CLI runner for chaos drills.

Usage::

    # CI / dev — mock mode is the default.
    python scripts/chaos/run_chaos_drill.py --scenario kill_primary_region

    # Production drill (requires explicit confirmation).
    python scripts/chaos/run_chaos_drill.py \\
        --scenario network_partition \\
        --tier production \\
        --i-understand-this-runs-against-real-postgres

The runner writes a JSON report under ``~/.novel-fusion/chaos_reports/``:
``chaos-<scenario>-<UTC-timestamp>.json``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow ``python scripts/chaos/run_chaos_drill.py`` from the project
# root.  Insert the scripts/ directory into sys.path so the ``chaos``
# package + ``scripts`` itself resolve.
_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from chaos import PostgresChaos, list_scenarios  # noqa: E402
from chaos.rto_rpo import (  # noqa: E402
    measure_rpo,
    measure_rto,
    persist_result,
)


def _default_reports_dir() -> Path:
    base = Path(os.environ.get("NOVEL_FUSION_HOME", "~/.novel-fusion")).expanduser()
    return base / "chaos_reports"


def _write_report(report: dict, reports_dir: Path | None = None) -> Path:
    out_dir = reports_dir or _default_reports_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = f"chaos-{report['scenario_name']}-{stamp}.json"
    target = out_dir / name
    target.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a V2.7 chaos drill.")
    parser.add_argument(
        "--scenario",
        required=True,
        choices=list_scenarios() or ["kill_primary_region"],
        help="Scenario name (run --list-scenarios to see all).",
    )
    parser.add_argument(
        "--list-scenarios",
        action="store_true",
        help="Print the registered scenarios and exit.",
    )
    parser.add_argument(
        "--tier",
        choices=("mock", "production"),
        default="mock",
        help="Mock = in-memory stub (CI default). Production = real Postgres.",
    )
    parser.add_argument(
        "--i-understand-this-runs-against-real-postgres",
        action="store_true",
        help="Mandatory safety flag for --tier production.",
    )
    parser.add_argument(
        "--async-replication",
        action="store_true",
        help="Use the async RPO budget (5s) instead of sync (0s).",
    )
    parser.add_argument(
        "--reports-dir",
        default=None,
        help="Override the JSON report directory (default ~/.novel-fusion/chaos_reports/).",
    )
    parser.add_argument(
        "--persist",
        action="store_true",
        help="Persist the result to ~/.novel-fusion/chaos_results.db (SQLite).",
    )
    args = parser.parse_args(argv)

    if args.list_scenarios:
        for name in list_scenarios():
            print(name)
        return 0

    if args.tier == "production" and not args.i_understand_this_runs_against_real_postgres:
        print(
            "[ERR] --tier production requires "
            "--i-understand-this-runs-against-real-postgres as a safety gate.",
            file=sys.stderr,
        )
        return 2

    # Build the orchestrator.  Production callers must wire their own
    # connection_factory; the runner refuses to auto-build one.
    mock = args.tier == "mock"
    if mock:
        chaos = PostgresChaos(mock=True)
    else:
        # Production drills connect via the operator-supplied factory.
        # We don't read environment variables here — operators wire it
        # through their platform (Kubernetes Secret + init container).
        try:
            from web_monolith.storage.pool import PostgresPool
            pool = PostgresPool()
            chaos = PostgresChaos(
                mock=False,
                connection_factory=lambda: pool,
            )
        except Exception as exc:
            print(
                f"[ERR] production tier requires a wired PostgresPool: {exc!r}",
                file=sys.stderr,
            )
            return 3

    # Measure RTO + RPO.
    rto = measure_rto(
        args.scenario,
        chaos=chaos,
        async_replication=args.async_replication,
    )
    rpo = measure_rpo(
        args.scenario,
        chaos=chaos,
        async_replication=args.async_replication,
    )

    report = {
        "scenario_name": args.scenario,
        "tier": args.tier,
        "async_replication": bool(args.async_replication),
        "rto": rto.to_dict(),
        "rpo": rpo.to_dict(),
        "within_slo": bool(rto.within_slo and rpo.within_slo),
        "measured_at": datetime.now(timezone.utc).isoformat(),
    }

    target = _write_report(report, Path(args.reports_dir) if args.reports_dir else None)
    print(f"[OK] chaos drill report written: {target}")

    if args.persist:
        # Persist the RTO row (the canonical SLO comparison point).
        row_id = persist_result(rto)
        print(f"[OK] persisted chaos result row_id={row_id}")

    # Exit non-zero when out-of-SLO so CI fails fast.
    if not report["within_slo"]:
        print(
            f"[WARN] scenario {args.scenario} outside SLO: "
            f"rto={rto.rto_s:.3f}s rpo={rpo.rpo_s:.3f}s",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())