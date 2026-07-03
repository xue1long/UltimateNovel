"""check_analyzer_phases.py — 校验 L3+ change_plan 必含 systematic_debugging 四阶段。

[source: obra/superpowers@systematic-debugging] NO FIXES WITHOUT ROOT CAUSE INVESTIGATION.

校验对象:change_plan.json。当 modify_action 涉及 L3(cross_skill_absorb)或
核心改动时,必含 phase_1_reproduce / phase_2_locate / phase_3_hypothesize /
phase_4_verify 四段,任一缺即 FAIL。L1/L2 只推荐不强制。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 强制要求四阶段字段的 modify_action 取值
PHASE_REQUIRED_ACTIONS = {"cross_skill_absorb", "core_logic_fix"}


def _load(path):
    if path:
        p = Path(path)
        if not p.exists():
            print(f"[ERR] 文件不存在: {p}", file=sys.stderr)
            sys.exit(2)
        return json.loads(p.read_text(encoding="utf-8")), str(p)
    raw = sys.stdin.read()
    if not raw.strip():
        print("[ERR] stdin 为空", file=sys.stderr)
        sys.exit(2)
    return json.loads(raw), "<stdin>"


def _check_phase(ph, name, errors):
    """单阶段段非空性校验"""
    if not isinstance(ph, dict):
        errors.append(f"{name} 段必须是 dict,目前缺失或非 dict")
        return
    if not ph:
        errors.append(f"{name} 段不可为空 dict")
        return
    # 至少要有一个可读字段(command / test_command / test_exit_code / observation / outcome 任一)
    expected_fields = {"command", "test_command", "observation", "outcome",
                      "file_candidates", "hypotheses", "chosen", "exit_code"}
    if not any(k in ph for k in expected_fields):
        errors.append(
            f"{name} 段含 dict 但缺关键字段,至少需一个 of "
            f"{sorted(expected_fields)}"
        )


def validate(change_plan):
    errors = []
    if not isinstance(change_plan, dict):
        return [f"change_plan 顶层必须是 JSON object,实际是 {type(change_plan).__name__}"]

    action = change_plan.get("modify_action")
    if action not in PHASE_REQUIRED_ACTIONS:
        # L1/L2 不强制 — 但提示
        return errors

    # 1. Root cause 段
    root_cause = change_plan.get("root_cause")
    if not isinstance(root_cause, dict) or not root_cause:
        errors.append("root_cause 必填(dict)且非空")

    # 2. systematic_debugging 段(必含 phase_1..4 子键)
    sd = change_plan.get("systematic_debugging")
    if not isinstance(sd, dict):
        errors.append("systematic_debugging 段必填(dict)")
        return errors

    for phase_key in ("phase_1_reproduce", "phase_2_locate",
                      "phase_3_hypothesize", "phase_4_verify"):
        _check_phase(sd.get(phase_key), f"systematic_debugging.{phase_key}", errors)

    # Phase 4 outcome 必为 confirmed 才能继续(否则走 L4 降级)
    p4 = sd.get("phase_4_verify") if isinstance(sd, dict) else None
    if isinstance(p4, dict):
        outcome = p4.get("outcome")
        if outcome not in ("confirmed", "refuted"):
            errors.append(
                f"systematic_debugging.phase_4_verify.outcome 必为 "
                f"'confirmed' 或 'refuted',目前={outcome!r}"
            )
        if outcome == "refuted":
            errors.append(
                "Phase 4 outcome=refuted → 需降级为 L4 core_logic_fix 或 "
                "回 P3 重做 — 当前 change_plan 不应继续"
            )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 L3+ change_plan 必含 systematic_debugging 四阶段")
    parser.add_argument("--path", help="change_plan JSON 文件路径;省略则读 stdin")
    args = parser.parse_args()

    if not args.path and sys.stdin.isatty():
        print("⊘ analyzer_phases: 无 --path 且 stdin 为空;跳过")
        return 0
    try:
        record, source = _load(args.path)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] 读取失败: {exc}", file=sys.stderr)
        return 2

    errors = validate(record)
    if errors:
        print(f"✗ analyzer_phases 校验失败({source}):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ analyzer_phases 校验通过({source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
