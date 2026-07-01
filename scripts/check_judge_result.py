"""check_judge_result.py — 校验 judge 输出的 JudgeResult（基于 JudgeResult.schema.md §2-§3）。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# JudgeResult.schema.md §2
VALID_LEVELS = {"L1", "L2", "L3", "L4", "L1_ARCHIVE_WAKEUP"}
VALID_STATUS = {"approved", "rejected"}
VALID_SECTIONS = {"runtime_params", "evolvable_section"}  # 禁止 core_body

# §2.4 reject_reason.failed_check 合法值
VALID_FAILED_CHECK = {
    "pain_trigger",
    "skill_permission",
    "global_quota",
    "level_judgment",
    "l1_param_delta",
    "l3_admission",
    "circuit_breaker",
    "schema_violation",
    "core_body_touched",
    "archive_locked",
}

# semver: 与 check_rules_json.py / check_audit_record.py 保持一致（X.Y.Z[-pre]）
# V1.1 起允许 pre-release tag, 例如 "1.1.0-pre" / "1.1.0-rc.1"
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")

# ISO8601 粗匹配；精确解析交给 datetime.fromisoformat（与 check_audit_record.py 同源）
ISO8601_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$"
)


def _parse_iso(ts: str) -> bool:
    if not ISO8601_PATTERN.match(ts):
        return False
    try:
        # Python 3.10 不直接支持 "Z" → 替换为 +00:00
        normalized = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
        datetime.fromisoformat(normalized)
        return True
    except ValueError:
        return False


def _load(path: str | None) -> tuple[object, str]:
    if path:
        p = Path(path)
        if not p.exists():
            print(f"[ERR] 文件不存在: {p}", file=sys.stderr)
            sys.exit(2)
        try:
            return json.loads(p.read_text(encoding="utf-8")), str(p)
        except json.JSONDecodeError as exc:
            print(f"[ERR] JSON 解析失败 ({p}): {exc}", file=sys.stderr)
            sys.exit(2)
    raw = sys.stdin.read()
    if not raw.strip():
        print("[ERR] stdin 为空", file=sys.stderr)
        sys.exit(2)
    try:
        return json.loads(raw), "<stdin>"
    except json.JSONDecodeError as exc:
        print(f"[ERR] stdin JSON 解析失败: {exc}", file=sys.stderr)
        sys.exit(2)


def validate(jr: object) -> tuple[list[str], list[str]]:
    """返回 (errors, warnings)。errors → 失败；warnings → 严重 case 但不退出非零。"""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(jr, dict):
        return ([f"JudgeResult 顶层必须是 JSON object，实际是 {type(jr).__name__}"], [])

    # status
    status = jr.get("status")
    if status not in VALID_STATUS:
        errors.append(f"status={status!r} 不在 {{'approved','rejected'}}")
    else:
        # level 必填 + 枚举
        level = jr.get("level")
        if not isinstance(level, str):
            errors.append("level 字段必填且必须是 string")
        elif level not in VALID_LEVELS:
            errors.append(
                f"level={level!r} 不在合法集合 {sorted(VALID_LEVELS)}"
            )

        # section 校验（禁止 core_body）
        section = jr.get("section")
        if isinstance(section, str):
            if section == "core_body":
                errors.append("section=core_body 严禁（executor 端硬拦截）")
            elif section not in VALID_SECTIONS:
                errors.append(
                    f"section={section!r} 不在合法集合 {sorted(VALID_SECTIONS)}"
                )

        # approved 时 level 必须是 L1-L4 之一（注意 L1_ARCHIVE_WAKEUP 仍算 approved，但走专属通道）
        if status == "approved":
            if isinstance(level, str) and level not in VALID_LEVELS:
                errors.append("approved 状态 level 必须是 L1/L2/L3/L4/L1_ARCHIVE_WAKEUP 之一")

        # reject_reason 三件套校验
        rr = jr.get("reject_reason")
        if status == "rejected":
            if rr is None:
                errors.append("rejected 时 reject_reason 必须非 null")
            elif not isinstance(rr, dict):
                errors.append("reject_reason 必须是 object")
            else:
                fc = rr.get("failed_check")
                if fc not in VALID_FAILED_CHECK:
                    errors.append(
                        f"reject_reason.failed_check={fc!r} 不在合法集合 "
                        f"{sorted(VALID_FAILED_CHECK)}"
                    )
                ev = rr.get("evidence")
                if not isinstance(ev, dict):
                    errors.append("reject_reason.evidence 必填（dict）")
                rem = rr.get("remediation")
                if not isinstance(rem, str) or not rem.strip():
                    errors.append("reject_reason.remediation 必填且非空 string")
        elif status == "approved":
            # 严重 case：approved 但 reject_reason != null → 警告（schema §3 状态机明令禁止半通过）
            if rr is not None:
                warnings.append(
                    "approved 但 reject_reason != null —— 这是 schema §3 禁止的'半通过'状态"
                )

    # 元数据三件套：version / task_id / timestamp
    version = jr.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("version 必填（string, semver）")
    elif not SEMVER_PATTERN.match(version):
        errors.append(f"version={version!r} 不是合法 semver（X.Y.Z）")
    if not isinstance(jr.get("task_id"), str):
        errors.append("task_id 必填（string）")
    ts = jr.get("timestamp")
    if not isinstance(ts, str) or not ts.strip():
        errors.append("timestamp 必填（string, ISO8601）")
    elif not _parse_iso(ts):
        errors.append(f"timestamp={ts!r} 不是合法 ISO8601")

    # V1.1 M5 · preflight_plan optional 校验(独立校验块,不与 evaluation_report 耦合)
    preflight = jr.get("preflight_plan")
    if preflight is not None:
        if not isinstance(preflight, dict):
            errors.append("preflight_plan 必须是 object")
        else:
            steps = preflight.get("steps", [])
            if not isinstance(steps, list):
                errors.append("preflight_plan.steps 必须是 array")
            elif len(steps) > 10:
                errors.append(f"preflight_plan.steps 长度 {len(steps)} 超过上限 10")
            else:
                for i, step in enumerate(steps):
                    if not isinstance(step, dict):
                        errors.append(f"preflight_plan.steps[{i}] 必须是 object")
                    elif not step.get("actor"):
                        errors.append(f"preflight_plan.steps[{i}].actor 必填")
            gates = preflight.get("gates", [])
            if not isinstance(gates, list):
                errors.append("preflight_plan.gates 必须是 array")
            elif len(gates) > 5:
                errors.append(f"preflight_plan.gates 长度 {len(gates)} 超过上限 5")
            else:
                for i, gate in enumerate(gates):
                    if not isinstance(gate, dict):
                        errors.append(f"preflight_plan.gates[{i}] 必须是 object")
                    elif not gate.get("metric"):
                        errors.append(f"preflight_plan.gates[{i}].metric 必填")
            rollback = preflight.get("rollback", {})
            if not isinstance(rollback, dict):
                errors.append("preflight_plan.rollback 必须是 object")
            else:
                vector = rollback.get("vector", "")
                if not vector:
                    errors.append("preflight_plan.rollback.vector 必填")
                elif len(vector) > 200:
                    errors.append(f"preflight_plan.rollback.vector 长度 {len(vector)} 超过上限 200")

    # V1.1 M5 · evaluation_report optional 校验(独立校验块,不与 preflight_plan 耦合)
    eval_report = jr.get("evaluation_report")
    if eval_report is not None:
        if not isinstance(eval_report, dict):
            errors.append("evaluation_report 必须是 object")
        else:
            if "acceptance_passed" not in eval_report:
                errors.append("evaluation_report.acceptance_passed 必填")
            elif not isinstance(eval_report["acceptance_passed"], bool):
                errors.append("evaluation_report.acceptance_passed 必须是 bool")
            # 其他字段宽松校验(可选)

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 JudgeResult JSON 字段")
    parser.add_argument("--path", help="JudgeResult JSON 文件路径；省略则读 stdin")
    args = parser.parse_args()

    if not args.path and sys.stdin.isatty():
        print("⊘ judge_result: 无 --path 且 stdin 为空；跳过（待提供 fixture）")
        return 0

    try:
        jr, source = _load(args.path)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] 读取失败: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate(jr)

    for w in warnings:
        print(f"[WARN] {w}", file=sys.stderr)

    if errors:
        print(f"✗ JudgeResult 校验失败（{source}）：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ JudgeResult 校验通过（{source}）")
    if warnings:
        return 0  # 警告不阻断
    return 0


if __name__ == "__main__":
    sys.exit(main())
