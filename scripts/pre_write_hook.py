"""pre_write_hook.py - Claude Code PreToolUse 钩子:硬拦截硬保护规则。

从 stdin 读 JSON:{"tool_name": "Write|Edit", "tool_input": {"file_path": "...", "content": "..."}}

退出码:
  0 = 放行
  2 = 阻断(在 stderr 输出原因)

[V1.1.2 superpowers 借鉴加固]
新增:
- 内容层 hedge-word 拦截(executor 写"应该/大概/似乎完成"等完成态 hedge)
- 路径层加宽:.claude/agents/*.md 扁平文件等同 Mavis agent.md 保护
- 新 subagent 保护:non-warehouse 写 raw/ 仍由 enabled_agent_set 控制
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# ──────────────────────────────────────────────────────────────
# 路径层硬墙(命中即阻断)
# ──────────────────────────────────────────────────────────────
FORBIDDEN_PATTERNS = [
    (re.compile(r"\bcore_body\b", re.IGNORECASE), "core_body 改红牌"),
    (re.compile(r"(^|/)\.claude[/\\]rules\.json$", re.IGNORECASE),
     "rules.json 改红牌"),
    # Mavis 模式:.claude/agents/<name>/agent.md
    (re.compile(r"(^|/)\.claude[/\\]agents[/\\][^/\\]+/agent\.md$", re.IGNORECASE),
     ".claude/agents/<name>/agent.md 改红牌"),
    # Claude Code 模式:.claude/agents/<name>.md 扁平 — V1.1.2 加固
    (re.compile(r"(^|/)\.claude[/\\]agents[/\\]skill-evolution-[^/\\]+\.md$", re.IGNORECASE),
     ".claude/agents/skill-evolution-*.md 改红牌(V1.1.2:防 Claude Code 模式 prompt 漂移)"),
]

# 内容层 hedge-word(命中+路径含 core IRON-LAW 关键词文件)
HEDGE_WORD_PATTERNS = [
    (re.compile(r"应该[有跑过通过]+的?(?:[完了好]|pass)"), "hedged completion"),
    (re.compile(r"大概[有跑过通过]+了?"), "hedged completion"),
    (re.compile(r"似乎[有跑过通过]+了?"), "hedged completion"),
    (re.compile(r"看起来(?:过了?|好了?|没事了?)"), "hedged completion"),
    (re.compile(r"差不多(?:过了?|好了?)"), "hedged completion"),
]

# 哪些文件路径属于"应严格无 hedge"的范围(内容层 hedge 检查)
HEDGE_STRICT_PATHS = [
    re.compile(r"(^|/)\.claude[/\\]agents[/\\]skill-evolution-executor\.md$", re.IGNORECASE),
    re.compile(r"(^|/)\.claude[/\\]agents[/\\]skill-evolution-auditor\.md$", re.IGNORECASE),
]

# 白名单前缀:命中放行(限于 .workspaces/skill-evolution/)
ALLOWED_WRITE_PREFIXES = (
    ".workspaces/skill-evolution/",
)


def check_forbidden(file_path):
    """规则 1:检查绝对禁区路径。命中返回原因;未命中返回 None。

    例外:.claude/agents/skill-evolution-*.md 扁平文件可**新建**,但已存在的
    文件**禁止**直接 Write/Edit(防 prompt 漂移)——只有 factory 流(Refine
    / Fusion / Trainer 走 task_update.py + scripts/installer.* 等)能修改。
    """
    normalized = file_path.replace("\\", "/").lstrip("/")
    for pattern, reason in FORBIDDEN_PATTERNS:
        if re.search(pattern, file_path):
            # 扁平 subagent .md 例外:文件不存在则允许创建
            flat_pattern = re.compile(
                r"(^|/)\.claude[/\\]agents[/\\]skill-evolution-[^/\\]+\.md$", re.IGNORECASE)
            if flat_pattern.search(file_path):
                abs_path = Path(normalized)
                if not abs_path.exists():
                    return None  # 允许新建
            return f"写入 {file_path} 被拦截——{reason}"
    return None


def check_task_file_direct_write(file_path):
    """规则 2:写任务文件必须走 task_update.py 增量合并。"""
    normalized = file_path.replace("\\", "/")
    stripped = normalized.lstrip("/").lstrip("./")
    if "workspaces/skill-evolution/tasks/evolve-" in stripped and stripped.endswith(".json"):
        return (
            f"任务文件必须通过 scripts/task_update.py 增量合并,"
            f"禁止直接 Write/Edit:{file_path}"
        )
    return None


def check_hedge_words(file_path, content):
    """规则 3 [V1.1.2 借鉴]:严格路径下文件内容含 hedge 词即阻断。"""
    if not content:
        return None
    # 仅在严格路径下生效
    if not any(p.search(file_path) for p in HEDGE_STRICT_PATHS):
        return None
    for pattern, reason in HEDGE_WORD_PATTERNS:
        if pattern.search(content):
            return (
                f"写入 {file_path} 含 hedge 完成声明({reason})——"
                f"[source: obra/superpowers@verification-before-completion] "
                f"Iron Law 禁止 hedge,必须改成带证据的具体陈述"
            )
    return None


def check_allowed_prefix(file_path):
    normalized = file_path.replace("\\", "/")
    return any(normalized.startswith(p) for p in ALLOWED_WRITE_PREFIXES)


def main():
    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        return 0  # 解析失败放行(不阻断 harness)

    tool = payload.get("tool_name", "")
    if tool not in ("Write", "Edit"):
        return 0  # 非 Write/Edit 工具放行

    tool_input = payload.get("tool_input", {}) or {}
    file_path = tool_input.get("file_path", "")
    if not file_path:
        return 0

    # 规则 1:绝对禁区(最高优先级)
    forbidden_msg = check_forbidden(file_path)
    if forbidden_msg is not None:
        print(f"BLOCKED: {forbidden_msg}", file=sys.stderr)
        return 2

    # 规则 2:写任务文件必须走 task_update.py
    task_file_msg = check_task_file_direct_write(file_path)
    if task_file_msg is not None:
        print(f"BLOCKED: {task_file_msg}", file=sys.stderr)
        return 2

    # 规则 3 [V1.1.2]:严格路径下的 hedge-word 内容层检查
    content = tool_input.get("content", "") or tool_input.get("new_string", "")
    hedge_msg = check_hedge_words(file_path, content)
    if hedge_msg is not None:
        print(f"BLOCKED: {hedge_msg}", file=sys.stderr)
        return 2

    # 规则 4:白名单前缀(放行已通过 1-3 的写)
    if not check_allowed_prefix(file_path):
        return 0  # executor 写 Skill 正式文件放行(已通过规则 1)

    return 0


if __name__ == "__main__":
    sys.exit(main())
