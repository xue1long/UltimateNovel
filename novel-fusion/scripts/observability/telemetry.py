"""Monitor telemetry collection for novel-fusion Phase 1 W1.

Implements 4 metrics per V1.2 decision vote:
1. patch_apply_latency_ms
2. check_all_pass_rate
3. manifest_schema_violation_count
4. ai_tic_match_rate

Usage:
    from telemetry import collect_all_metrics
    metrics = collect_all_metrics(repo_root=Path('.'))
    print(metrics)
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def patch_apply_latency_ms(repo_root: Path) -> dict[str, Any]:
    """Measure apply_patch.py execution time in ms."""
    script = repo_root / "novel-fusion" / "docs" / "rules-json-patch" / "apply_patch.py"
    if not script.exists():
        return {"value": None, "error": "apply_patch.py not found"}

    start = time.perf_counter()
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=repo_root,
            capture_output=True,
            timeout=10,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000
        return {
            "value": round(elapsed_ms, 1),
            "unit": "ms",
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"value": None, "error": "timeout (>10s)"}


def check_all_pass_rate(repo_root: Path) -> dict[str, Any]:
    """Run check_all.py against the parent repo and return pass count."""
    parent_script = repo_root / "scripts" / "check_all.py"
    if not parent_script.exists():
        return {"value": None, "error": "check_all.py not found"}

    try:
        result = subprocess.run(
            [sys.executable, str(parent_script), "--root", "."],
            cwd=repo_root,
            capture_output=True,
            timeout=30,
        )
        output = result.stdout.decode("utf-8", errors="ignore")
        m = re.search(r"通过:\s*(\d+)\s*/\s*(\d+)", output)
        if m:
            passed, total = int(m.group(1)), int(m.group(2))
            return {
                "value": f"{passed}/{total}",
                "passed": passed,
                "total": total,
                "rate": round(passed / total, 4) if total > 0 else 0,
            }
        return {"value": None, "error": "could not parse check_all output"}
    except subprocess.TimeoutExpired:
        return {"value": None, "error": "timeout (>30s)"}


def manifest_schema_violation_count(repo_root: Path) -> dict[str, Any]:
    """Run check_fusion_manifest.py against packages/*/fusion-manifest.json."""
    script_abs = repo_root / "novel-fusion" / "scripts" / "check_fusion_manifest.py"
    if not script_abs.exists():
        return {"value": None, "error": "check_fusion_manifest.py not found"}

    try:
        result = subprocess.run(
            [sys.executable, str(script_abs), "--root", "."],
            cwd=repo_root / "novel-fusion",
            capture_output=True,
            timeout=15,
        )
        output = result.stdout.decode("utf-8", errors="ignore")
        violations = re.findall(r"rule_(\d+)_violation_count:\s*(\d+)", output)
        # Count "[schema_valid]" / "[license_compatible]" error lines as the
        # real violation count (the script prints them inline per manifest).
        error_count = len(re.findall(r"^\s*\[(?:schema_valid|license_compatible|qg_weights_sum_to_one|rules_path_resolvable|layer_qg_coupling|deps_version_resolved|rollback_vector_format|fixtures_aligned_with_runner|audit_metadata_complete|qg_pass|fusion_run_replayable)\]",
                                     output, flags=re.MULTILINE))
        if error_count == 0:
            error_count = output.count("ERROR")
        return {
            "value": error_count,
            "exit_code": result.returncode,
            "exit_code_meaning": {
                0: "all pass",
                2: "no manifests found",
                3: "R1 schema",
                4: "R3 license",
                5: "R5 qg weights",
                6: "R8 rules_path",
                7: "R2/R4/R7/R9/R10 other",
            }.get(result.returncode, "unknown"),
            "per_rule_violations": {f"rule_{r}": int(v) for r, v in violations},
        }
    except subprocess.TimeoutExpired:
        return {"value": None, "error": "timeout (>15s)"}


def ai_tic_match_rate(repo_root: Path) -> dict[str, Any]:
    """For a sample chapter, run AI-tic 59 rules and report match rate.

    Phase 1 W1 stub: counts regex pattern matches from the unified rule table
    against the sample chapter and reports a mechanical match rate. Real
    LLM-judge-based evaluation of the 31 SOFT rules is deferred to Phase 2 W6.
    """
    sample = repo_root / "novel-fusion" / "tests" / "fixtures" / "sample_chapter.md"
    if not sample.exists():
        return {"value": None, "error": "sample_chapter.md fixture not yet created"}

    text = sample.read_text(encoding="utf-8")
    rules_table = repo_root / "novel-fusion" / "docs" / "ai-tic-unified-rule-table.md"

    # Mechanical trigger probes over the sample text
    triggers: dict[str, str] = {
        "slop-banned-tier1:delve": r"\bdelve\b",
        "in-that-moment-stamp": r"\bIn that moment\b",
        "staccato-single-sentence-chain": r"(?:^|\n)[^\n]{1,200}\.\s*(?:\n[^\n]{1,200}\.\s*){2,}",
        "sensory-tricolon": r"\b(hear|see|smell|taste|feel|touch|whisper|wind|smoke)\b[^.]*\b\1\b[^.]*\b\1\b",
    }

    hits = {name: len(re.findall(pat, text, flags=re.IGNORECASE | re.MULTILINE))
            for name, pat in triggers.items()}
    matched = sum(1 for v in hits.values() if v > 0)
    total = 59  # full rule table; only the four probed above are exercised in W1

    return {
        "value": round(matched / 4, 4),  # ratio against probed subset
        "note": "Phase 1 W1: stub probes 4 mechanical rules; Phase 2 W6 will run full LLM-judge on all 59.",
        "rules_total": total,
        "hard_rules": 26,
        "soft_rules": 31,
        "info_rules": 2,
        "probed_subset": 4,
        "subset_matched": matched,
        "rule_table_present": rules_table.exists(),
        "trigger_hits": hits,
    }


def collect_all_metrics(repo_root: Path = Path(".")) -> dict[str, Any]:
    """Collect all 4 metrics. Returns JSON-serializable dict."""
    return {
        "collected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "patch_apply_latency_ms": patch_apply_latency_ms(repo_root),
        "check_all_pass_rate": check_all_pass_rate(repo_root),
        "manifest_schema_violation_count": manifest_schema_violation_count(repo_root),
        "ai_tic_match_rate": ai_tic_match_rate(repo_root),
    }


if __name__ == "__main__":
    repo = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    metrics = collect_all_metrics(repo)
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
