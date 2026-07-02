"""state_machine.py - 11 状态合法转换表校验工具。
来源契约:shared/MESSAGE-BUS.md §3.2 + shared/message_bus.py:33-44 + .claude/state_machine.json。
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

CANONICAL_STATES = frozenset({
    "pending", "analyzing", "planned", "judging",
    "executing", "observing", "pending_approve",
    "finished", "rejected", "rollback", "archived",
})

ALLOWED_FLOW = {
    "pending":         frozenset({"analyzing", "rejected"}),
    "analyzing":       frozenset({"planned", "rejected"}),
    "planned":         frozenset({"judging", "rejected"}),
    "judging":         frozenset({"executing", "pending_approve", "rejected"}),
    "executing":       frozenset({"observing", "finished", "rollback"}),
    "observing":       frozenset({"finished", "rollback"}),
    "pending_approve": frozenset({"executing", "rejected"}),
    "finished":        frozenset({"archived"}),
    "rejected":        frozenset({"archived"}),
    "rollback":        frozenset({"archived"}),
    "archived":        frozenset(),
}

# V1.1.1 升级(ADR-017 close-gap):所有 owner 改为 frozenset,
# change_plan 允许多 owner(V1.1 4 个 factory 角色 + V1.0 analyze_agent)。
# 业务侧使用 operator in MODULE_OWNER[stage] 做 set-membership 判断,
# 单元素 frozenset 与原字符串行为兼容。
MODULE_OWNER = {
    "context":        frozenset({"monitor_agent"}),
    "change_plan":    frozenset({
        # V1.0 baseline
        "analyze_agent",
        # V1.1 factory 角色(ADR-009/010 规划,V1.1.1 落 bus)
        "refine_agent", "fusion_agent", "workflow_builder_agent",
        # V1.1.1 第 4 个 factory 角色(ADR-018,封装 SkillOpt)
        "trainer_agent",
    }),
    "judge_result":   frozenset({"judge_agent"}),
    "execute_result": frozenset({"execute_agent"}),
}

VALID_OPERATORS = frozenset({
    # V1.0 baseline 6 个
    "monitor_agent", "analyze_agent", "judge_agent",
    "execute_agent", "audit_agent", "human",
    # V1.1(per ADR-009/010,V1.1.1 retroactively 落 bus)
    "refine_agent", "fusion_agent", "workflow_builder_agent",
    # V1.1.1(per ADR-018)
    "trainer_agent",
})

DEFAULT_STATE_MACHINE_PATH = Path(".claude/state_machine.json")


def assert_valid_state(state):
    if state not in CANONICAL_STATES:
        raise ValueError(
            f"非法状态名: {state!r}; 合法值 = {sorted(CANONICAL_STATES)}"
        )


def assert_valid_transition(current, new):
    assert_valid_state(current)
    assert_valid_state(new)
    allowed = ALLOWED_FLOW.get(current, frozenset())
    if new not in allowed:
        raise RuntimeError(
            f"非法状态流转: {current} -> {new}; "
            f"合法下一态 = {sorted(allowed) if allowed else '终态(无 outbound)'}"
        )


def load_state_machine_from_json(path=DEFAULT_STATE_MACHINE_PATH):
    if not path.exists():
        raise FileNotFoundError(f"state_machine.json 不存在: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    json_states = set(data.get("canonical_states", []))
    if json_states != CANONICAL_STATES:
        raise RuntimeError(
            f"state_machine.json canonical_states 与 Python 常量不一致"
        )
    return data


def main():
    parser = argparse.ArgumentParser(description="11 状态合法转换表校验工具")
    parser.add_argument("--check-transition", nargs=2, metavar=("CURRENT", "NEW"))
    parser.add_argument("--check-state", metavar="STATE")
    parser.add_argument("--dump", action="store_true")
    args = parser.parse_args()
    try:
        if args.check_transition:
            current, new = args.check_transition
            assert_valid_transition(current, new)
            print(f"OK: {current} -> {new}")
        elif args.check_state:
            assert_valid_state(args.check_state)
            print(f"OK: {args.check_state} is valid")
        elif args.dump:
            data = load_state_machine_from_json()
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            parser.print_help()
            return 1
        return 0
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
