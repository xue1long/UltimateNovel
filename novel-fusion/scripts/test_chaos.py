"""V2.7 subagent W — CI chaos test (mock-mode only).

Runs the chaos harness against the V2.6 in-memory storage fixtures
in mock mode; the suite MUST stay under 30s wall-clock so CI doesn't
time out.  Production drills are wired through
``scripts/chaos/run_chaos_drill.py --tier production`` (gated by
``--i-understand-this-runs-against-real-postgres``).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# Allow ``python scripts/test_chaos.py`` from the project root.
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
for _p in (str(_HERE), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import chaos  # noqa: E402
from chaos import PostgresChaos  # noqa: E402


# ---------------------------------------------------------------------------
# Scenarios exercised in CI
# ---------------------------------------------------------------------------


def run_scenario(scenario_name: str, **kwargs) -> dict:
    """Run one scenario in mock mode + return the JSON-ready result."""
    started = time.time()
    chaos_obj = PostgresChaos(mock=True)
    result = chaos_obj.run(scenario_name, **kwargs)
    elapsed = time.time() - started
    return {
        "scenario_name": scenario_name,
        "recovered": result.recovered,
        "rto_s": result.rto_s,
        "rpo_s": result.rpo_s,
        "data_loss": result.data_loss,
        "elapsed_s": elapsed,
        "metadata": dict(result.metadata),
    }


# ---------------------------------------------------------------------------
# CLI entry point (used by scripts/check_chaos.sh in CI)
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Run the canonical CI scenario set; return 0 when all green."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="CI chaos check (mock mode).")
    parser.add_argument(
        "--scenarios",
        nargs="*",
        default=[
            "kill_primary_region",
            "network_partition",
            "duplicate_writes",
            "region_total_loss",
        ],
        help="Subset of scenarios to run (default: 4 canonical).",
    )
    parser.add_argument(
        "--max-elapsed-s",
        type=float,
        default=30.0,
        help="Wall-clock budget for the entire suite (default 30s).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full JSON report.",
    )
    args = parser.parse_args(argv)

    started = time.time()
    results = [run_scenario(name) for name in args.scenarios]
    total = time.time() - started

    failures = [r for r in results if not r["recovered"]]
    within_budget = total <= args.max_elapsed_s

    summary = {
        "scenarios_run": len(results),
        "all_recovered": not failures,
        "elapsed_s": total,
        "within_budget": within_budget,
        "failures": [r["scenario_name"] for r in failures],
        "results": results,
    }

    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(f"=== test_chaos: {len(results)} scenarios in {total:.3f}s ===")
        for r in results:
            mark = "OK" if r["recovered"] else "FAIL"
            print(f"  [{mark}] {r['scenario_name']:<28} rto={r['rto_s']!r}")
        print(f"  within_budget={within_budget} failures={len(failures)}")

    if failures or not within_budget:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())