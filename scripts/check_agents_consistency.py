"""check_agents_consistency.py — 校验 5 个 agent.md 的一致性结构。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# 9 个 agent 名(MESSAGE-BUS.md §7 / README §5 / ADR-009 V1.1 factory / ADR-018 V1.1.1 trainer)
# V1.1.1 close-gap(per ADR-017):补齐 V1.1 工厂 4 个 subagent(orchestrator/refine/fusion/workflow)
# + V1.1.1 第 4 个 factory 角色(trainer),从 V1.0 5 个扩到 9 个。
EXPECTED_AGENTS = (
    # V1.0 baseline 5 个
    "skill-evolution-monitor",
    "skill-evolution-analyzer",
    "skill-evolution-judge",
    "skill-evolution-executor",
    "skill-evolution-auditor",
    # V1.1 factory 4 个(ADR-009/010)
    "skill-evolution-orchestrator",
    "skill-evolution-refine",
    "skill-evolution-fusion",
    "skill-evolution-workflow",
    # V1.1.1 trainer(ADR-018)
    "skill-evolution-trainer",
)

# 必含 H2 章节
REQUIRED_SECTIONS = (
    "## Scope",
    "## How you work",
    "## Stop when",
)

# Proactivity 段标识（已建立约定——见 README §设计原则「两层职责隔离」）
PROACTIVITY_MARKERS = (
    "## Proactivity",
    "## Proactivity 行为补丁",
)

# frontmatter 解析
FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def _parse_frontmatter(text: str) -> dict[str, str]:
    """极简 YAML 解析：仅取 `key: value` 形式（足够 agent frontmatter 用）。"""
    m = FRONTMATTER_PATTERN.match(text)
    if not m:
        return {}
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            fm[key.strip()] = val.strip().strip("'").strip('"')
    return fm


def _check_agent(agent_md: Path, name: str) -> list[str]:
    errors: list[str] = []
    if not agent_md.exists():
        return [f"agent.md 不存在: {agent_md}"]

    text = agent_md.read_text(encoding="utf-8")
    fm = _parse_frontmatter(text)

    # frontmatter 校验
    if "name" not in fm:
        errors.append(f"[{name}] frontmatter 缺 'name'")
    elif fm["name"] != name:
        errors.append(f"[{name}] frontmatter name={fm['name']!r} 与目录名不匹配")

    if "description" not in fm:
        errors.append(f"[{name}] frontmatter 缺 'description'")
    elif not fm["description"].strip():
        errors.append(f"[{name}] frontmatter description 为空")

    # 必含 H2 章节
    for sec in REQUIRED_SECTIONS:
        if sec not in text:
            errors.append(f"[{name}] 缺必含章节: {sec}")

    # Proactivity 段（已建立约定）
    has_proactivity = any(marker in text for marker in PROACTIVITY_MARKERS)
    if not has_proactivity:
        errors.append(
            f"[{name}] 缺 Proactivity 行为补丁段（已建立约定，见 README 设计原则）"
        )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 5 个 agent.md 的一致性结构（frontmatter + 必含章节 + Proactivity 段）"
    )
    parser.add_argument("--root", help="项目根路径；默认 = 当前工作目录", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"[ERR] 根路径不存在: {root}", file=sys.stderr)
        return 2

    # 兼容双平台：Mavis 用 agents/skill-evolution-<role>/agent.md；
    # Claude Code 用 .claude/agents/skill-evolution-<role>.md。
    # 优先 .claude/（新模式），找不到再回退 agents/（旧模式）。
    candidates = []
    for name in EXPECTED_AGENTS:
        candidates.append((name, root / ".claude" / "agents" / f"{name}.md"))
        candidates.append((name, root / "agents" / name / "agent.md"))

    all_errors: list[str] = []
    found_agents: list[str] = []
    checked = set()
    for name, agent_md in candidates:
        if name in checked:
            continue  # 已找到，跳过 .claude 和 agents 双份
        if agent_md.exists():
            checked.add(name)
            found_agents.append(name)
            errs = _check_agent(agent_md, name)
            all_errors.extend(errs)

    if len(found_agents) < len(EXPECTED_AGENTS):
        missing = set(EXPECTED_AGENTS) - set(found_agents)
        all_errors.append(f"未找到 agents: {sorted(missing)}")

    if all_errors:
        print("✗ agents 一致性校验失败：", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ agents 一致性校验通过（{len(found_agents)}/{len(EXPECTED_AGENTS)} 个）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
