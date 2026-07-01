"""check_change_plan.py — 校验 analyzer 输出的 change_plan 文件（基于 TASK-MESSAGE-SCHEMA.md §3）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# TASK-MESSAGE-SCHEMA.md §3 + §3.1：modify_action 枚举值
VALID_MODIFY_ACTIONS = {
    "param_update",
    "rule_append",
    "cross_skill_absorb",
    "core_logic_fix",
}

# TASK-MESSAGE-SCHEMA.md §3.1：suggest_level 枚举
VALID_SUGGEST_LEVELS = {"L1", "L2", "L3", "L4"}

# 校验必填字段
REQUIRED_FIELDS = (
    "skill_id",
    "section",
    "modify_action",
    "riskSuggestion",
    "suggest_level",
)

# 必填字符串字段
STRING_FIELDS = ("skill_id", "section", "modify_action", "riskSuggestion", "suggest_level")

# section 合法值：与 schema §3.1 中 modify_path 形态一致；core_body 被 executor 端硬拦截
VALID_SECTIONS = {"runtime_params", "evolvable_section"}


def _load_input(path: str | None) -> tuple[object, str]:
    """读取 JSON 数据；返回 (parsed, source_label)。"""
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
    # stdin
    raw = sys.stdin.read()
    if not raw.strip():
        print("[ERR] stdin 为空；请通过 --path 指定文件或管道输入 JSON", file=sys.stderr)
        sys.exit(2)
    try:
        return json.loads(raw), "<stdin>"
    except json.JSONDecodeError as exc:
        print(f"[ERR] stdin JSON 解析失败: {exc}", file=sys.stderr)
        sys.exit(2)


def validate(plan: object) -> list[str]:
    """返回错误信息列表；空列表代表通过。"""
    errors: list[str] = []
    if not isinstance(plan, dict):
        return [f"change_plan 顶层必须是 JSON object，实际是 {type(plan).__name__}"]

    for field in REQUIRED_FIELDS:
        if field not in plan:
            errors.append(f"缺少必填字段: {field}")

    # 字符串字段类型校验
    for field in STRING_FIELDS:
        if field in plan and not isinstance(plan[field], str):
            errors.append(f"字段 {field} 必须是 string，实际是 {type(plan[field]).__name__}")

    # modify_action 枚举校验
    action = plan.get("modify_action")
    if isinstance(action, str) and action not in VALID_MODIFY_ACTIONS:
        errors.append(
            f"modify_action={action!r} 不在合法集合 "
            f"{sorted(VALID_MODIFY_ACTIONS)}（TASK-MESSAGE-SCHEMA.md §3）"
        )

    # suggest_level 枚举校验
    level = plan.get("suggest_level")
    if isinstance(level, str) and level not in VALID_SUGGEST_LEVELS:
        errors.append(
            f"suggest_level={level!r} 不在合法集合 {sorted(VALID_SUGGEST_LEVELS)}"
        )

    # riskSuggestion 枚举校验（用户任务里硬要求）
    risk = plan.get("riskSuggestion")
    if isinstance(risk, str) and risk not in VALID_SUGGEST_LEVELS:
        errors.append(
            f"riskSuggestion={risk!r} 不在合法集合 {sorted(VALID_SUGGEST_LEVELS)} "
            f"（analyser 必须从 {{L1,L2,L3,L4}} 中选一）"
        )

    # section 校验（禁止 core_body 路径）
    section = plan.get("section")
    if isinstance(section, str):
        if section == "core_body":
            errors.append("section=core_body 严禁（executor 端硬拦截）")
        elif section not in VALID_SECTIONS:
            errors.append(
                f"section={section!r} 不在合法集合 {sorted(VALID_SECTIONS)}"
            )

    # L3 跨技能必填 is_cross_learn + source_skill_id
    if isinstance(action, str) and action == "cross_skill_absorb":
        if not plan.get("is_cross_learn"):
            errors.append("L3 路径（cross_skill_absorb）必须 is_cross_learn=true")
        src = plan.get("source_skill_id")
        if not (isinstance(src, str) and src.strip()):
            errors.append("L3 路径必须填 source_skill_id（借鉴源 Skill ID）")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 change_plan JSON 字段")
    parser.add_argument("--path", help="change_plan JSON 文件路径；省略则读 stdin")
    args = parser.parse_args()

    # 无 --path 且 stdin 也无数据 → 跳过（Phase A1 约定：fixture 不存在不报错）
    if not args.path and sys.stdin.isatty():
        print("⊘ change_plan: 无 --path 且 stdin 为空；跳过（待提供 fixture）")
        return 0

    try:
        plan, source = _load_input(args.path)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] 读取失败: {exc}", file=sys.stderr)
        return 2

    errors = validate(plan)
    if errors:
        print(f"✗ change_plan 校验失败（{source}）：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ change_plan 校验通过（{source}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
