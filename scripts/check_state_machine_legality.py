"""check_state_machine_legality.py — 校验 MESSAGE-BUS 状态机合法转换（粗粒度）。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# MESSAGE-BUS.md §3.1 11 状态
CANONICAL_STATES = {
    "pending",
    "analyzing",
    "planned",
    "judging",
    "executing",
    "observing",
    "pending_approve",
    "finished",
    "rejected",
    "rollback",
    "archived",
}

# 状态行常见格式（兼容 §3.1 的反引号包裹形式）
STATE_LINE_PATTERN = re.compile(
    r"`(pending|analyzing|planned|judging|executing|observing|"
    r"pending_approve|finished|rejected|rollback|archived)`"
)

# 状态机段落锚点
SECTION_HEADERS = (
    "## 3. 状态机",
    "## 3 状态机",
    "### 3.1",
)


def _find_states_in_message_bus(md: Path) -> set[str]:
    """从 MESSAGE-BUS.md 状态机段落中提取出现过的状态名集合。"""
    if not md.exists():
        return set()
    text = md.read_text(encoding="utf-8")
    start = -1
    for header in SECTION_HEADERS:
        idx = text.find(header)
        if idx != -1:
            start = idx
            break
    if start == -1:
        region = text
    else:
        next_h2 = re.search(r"^## 4\.", text[start + 1 :], re.MULTILINE)
        if next_h2:
            region = text[start : start + 1 + next_h2.start()]
        else:
            region = text[start:]
    return set(STATE_LINE_PATTERN.findall(region))


def _check_handoff_in_agent(agent_md: Path) -> list[str]:
    """检查 agent.md 中声明的状态名是否合法（粗校验）。"""
    errors: list[str] = []
    if not agent_md.exists():
        return errors
    text = agent_md.read_text(encoding="utf-8")
    found = set(STATE_LINE_PATTERN.findall(text))
    unknown = found - CANONICAL_STATES
    if unknown:
        errors.append(f"{agent_md.parent.name}: 出现未识别状态名 {sorted(unknown)}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 MESSAGE-BUS 状态机合法转换（粗粒度）"
    )
    parser.add_argument("--root", help="项目根路径；默认 = 当前工作目录", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"[ERR] 根路径不存在: {root}", file=sys.stderr)
        return 2

    message_bus_md = root / "shared" / "MESSAGE-BUS.md"
    agents_dir = root / "agents"

    try:
        discovered = _find_states_in_message_bus(message_bus_md)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] 解析 MESSAGE-BUS.md 失败: {exc}", file=sys.stderr)
        return 2

    if not discovered:
        print(f"⊘ MESSAGE-BUS.md 中未提取到状态列表（{message_bus_md}），跳过")
        return 0

    missing = CANONICAL_STATES - discovered
    if missing:
        print(
            f"✗ MESSAGE-BUS.md 状态机不完整；缺少状态: {sorted(missing)}",
            file=sys.stderr,
        )
        return 1

    print(f"✓ MESSAGE-BUS.md 状态机完整（{len(discovered)} 个状态）")

    all_errors: list[str] = []
    # 兼容双平台：Mavis agents/skill-evolution-<role>/agent.md
    #            Claude Code .claude/agents/skill-evolution-<role>.md
    if agents_dir.exists():
        for agent_dir in sorted(agents_dir.iterdir()):
            if not agent_dir.is_dir():
                continue
            agent_md = agent_dir / "agent.md"
            all_errors.extend(_check_handoff_in_agent(agent_md))

    claude_agents = root / ".claude" / "agents"
    if claude_agents.exists():
        for agent_md in sorted(claude_agents.glob("*.md")):
            all_errors.extend(_check_handoff_in_agent(agent_md))

    if all_errors:
        print("✗ agent.md 状态引用校验发现问题：", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    n_dirs = (
        len([d for d in agents_dir.iterdir() if d.is_dir()]) if agents_dir.exists() else 0
    ) + (
        len(list(claude_agents.glob("*.md"))) if claude_agents.exists() else 0
    )
    print(f"✓ agent.md 状态引用粗校验通过（{n_dirs} 个 agent）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
