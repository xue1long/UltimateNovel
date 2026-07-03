#!/usr/bin/env python3
"""Apply novel-fusion Phase 0 rules.json patch.

Reads `.claude/rules.json`, merges the contents of
`evolution_factory.additions.json` into the `evolution_factory` key, writes back
the file. Auto-creates a timestamped `.bak` backup first.

NOTE (novel-fusion 框架仓版本):
    本脚本与 `evolution_factory.additions.json` 一同归档在
    `novel-fusion/docs/rules-json-patch/`,作为 Phase 0 设计交付物。
    **它必须在 skill-evolution-studio 父仓内运行**——本框架仓不内置
    `.claude/rules.json`。脚本内 `REPO_ROOT` 的 parents[N] 偏移在父仓
    与 novel-fusion 框架仓之间不一致;novel-fusion 框架仓运行本脚本
    时需要手动调整 REPO_ROOT 的 parents 索引(或直接置为父仓根路径)。

Usage (from skill-evolution-studio repo root):
    PYTHONIOENCODING=utf-8 python novel-fusion/docs/rules-json-patch/apply_patch.py

Exit codes:
    0 - success
    1 - rules.json missing
    2 - additions.json missing
    3 - additions.json malformed
    4 - rules.json malformed
    5 - key already exists (refusing to overwrite; rollback first)
    6 - rules.json has no evolution_factory key
"""
from __future__ import annotations
import json
import sys
import shutil
from datetime import datetime, timezone
from pathlib import Path

# REPO_ROOT = parent repo (skill-evolution-studio) root, where .claude/rules.json lives.
# 脚本位于 novel-fusion/docs/rules-json-patch/;parents 计算从框架仓相对路径出发:
# parents[0] = rules-json-patch/, [1] = docs/, [2] = novel-fusion/,
# parents[3] = skill-evolution-studio/  ← repo root
# 注意:父仓原版 parents[7] 的偏移已不再适用;Phase 0 实施时由 executor 调整。
REPO_ROOT = Path(__file__).resolve().parents[3]
RULES_JSON = REPO_ROOT / ".claude" / "rules.json"
ADDITIONS = Path(__file__).parent / "evolution_factory.additions.json"
BACKUP_SUFFIX = ".bak"


def main() -> int:
    if not RULES_JSON.exists():
        print(f"ERR: {RULES_JSON} not found", file=sys.stderr)
        return 1
    if not ADDITIONS.exists():
        print(f"ERR: {ADDITIONS} not found", file=sys.stderr)
        return 2

    # Load additions
    try:
        additions = json.loads(ADDITIONS.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERR: additions.json malformed: {e}", file=sys.stderr)
        return 3

    # Load rules.json
    try:
        rules = json.loads(RULES_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERR: rules.json malformed: {e}", file=sys.stderr)
        return 4

    # Ensure evolution_factory exists
    if "evolution_factory" not in rules:
        print("ERR: rules.json has no evolution_factory key", file=sys.stderr)
        return 6

    # Refuse overwrite of existing keys
    ef = rules["evolution_factory"]
    conflicts = [k for k in additions if k in ef]
    if conflicts:
        print(
            f"ERR: evolution_factory already contains: {conflicts}; "
            "rollback first or remove manually",
            file=sys.stderr,
        )
        return 5

    # Backup
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = RULES_JSON.with_suffix(RULES_JSON.suffix + BACKUP_SUFFIX + "." + ts)
    shutil.copy2(RULES_JSON, backup)
    print(f"backup created: {backup}")

    # Merge
    for k, v in additions.items():
        ef[k] = v

    # Write back with 2-space indent (matches existing style)
    RULES_JSON.write_text(
        json.dumps(rules, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"patched: added {list(additions.keys())} under evolution_factory")
    print(f"evolution_factory now has keys: {list(ef.keys())}")
    print()
    print("verify with:")
    print("  PYTHONIOENCODING=utf-8 python scripts/check_all.py --root .")
    print("rollback with:")
    print(
        f"  cp {backup} {RULES_JSON}    # Git Bash / WSL"
    )
    print(
        f"  copy {backup} {RULES_JSON}  # Windows cmd.exe"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
