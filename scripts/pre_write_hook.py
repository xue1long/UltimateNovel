"""pre_write_hook.py - Claude Code PreToolUse 钩子:硬拦截 4 条规则。

从 stdin 读 JSON:{"tool_name": "Write|Edit", "tool_input": {"file_path": "..."}}

退出码:
  0 = 放行
  2 = 阻断(在 stderr 输出原因)
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# 规则 1:绝对禁区(命中即阻断)
FORBIDDEN_PATTERNS = [
    (re.compile(r"\bcore_body\b", re.IGNORECASE), "core_body 改红牌"),
    (re.compile(r"(^|/)\.claude[/\\]rules\.json$"), "rules.json 改红牌"),
    (re.compile(r"(^|/)\.claude[/\\]agents[/\\][^/\\]+/agent\.md$", re.IGNORECASE),
     ".claude/agents/<name>/agent.md 改红牌"),
]

# 规则 3:白名单前缀(命中前缀放行;用于约束只能写 .workspaces/skill-evolution/)
ALLOWED_WRITE_PREFIXES = (
    ".workspaces/skill-evolution/",
)


def check_forbidden(file_path):
    """规则 1:检查绝对禁区。命中返回原因;未命中返回 None。"""
    for pattern, reason in FORBIDDEN_PATTERNS:
        if re.search(pattern, file_path):
            return f"写入 {file_path} 被拦截——{reason}"
    return None


def check_task_file_direct_write(file_path):
    """规则 2:写任务文件必须走 task_update.py 增量合并。
    禁止直接 Write/Edit .workspaces/skill-evolution/tasks/evolve-*.json。
    """
    normalized = file_path.replace("\\", "/")
    # 兼容绝对路径/相对路径：去掉前导 ./
    stripped = normalized.lstrip("/").lstrip("./")
    if "workspaces/skill-evolution/tasks/evolve-" in stripped and stripped.endswith(".json"):
        return (
            f"任务文件必须通过 scripts/task_update.py 增量合并,"
            f"禁止直接 Write/Edit:{file_path}"
        )
    return None


def check_allowed_prefix(file_path):
    """规则 3:白名单前缀检查。返回 True=放行, False=超出白名单。
    注意:白名单外的 executor 例外(可写 Skill 正式文件)由规则 1 core_body 拦截兜底。
    """
    normalized = file_path.replace("\\", "/")
    return any(normalized.startswith(p) for p in ALLOWED_WRITE_PREFIXES)


def main():
    # 从 stdin 读 JSON
    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        return 0  # 解析失败放行(不阻断 harness)

    tool = payload.get("tool_name", "")
    if tool not in ("Write", "Edit"):
        return 0  # 非 Write/Edit 工具放行

    file_path = payload.get("tool_input", {}).get("file_path", "")
    if not file_path:
        return 0  # 无 file_path 放行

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

    # 规则 3:白名单前缀检查
    # 命中白名单 -> 放行;未命中白名单 -> executor 例外(可写 Skill 正式文件)
    # 此处采用宽松策略:未命中白名单也放行,由规则 1 core_body 兜底拦截
    if not check_allowed_prefix(file_path):
        return 0  # executor 写 Skill 正式文件放行(已通过规则 1)

    return 0  # 放行


if __name__ == "__main__":
    sys.exit(main())
