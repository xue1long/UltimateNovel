#!/usr/bin/env python3
"""Rollback novel-fusion Phase 0 rules.json patch.

Finds the most recent `.bak.<timestamp>` file created by `apply_patch.py`,
restores it as `.claude/rules.json`. The added `fusion_license_policy` /
`novel_fusion` keys are removed implicitly because we restore the
pre-patch snapshot in full. Finally deletes the backup file.

NOTE (novel-fusion 框架仓版本):
    本脚本与 `evolution_factory.additions.json` 一同归档在
    `novel-fusion/docs/rules-json-patch/`,作为 Phase 0 设计交付物。
    **它必须在 skill-evolution-studio 父仓内运行**——本框架仓不内置
    `.claude/rules.json`。脚本内 `REPO_ROOT` 的 parents[N] 偏移在父仓
    与 novel-fusion 框架仓之间不一致;novel-fusion 框架仓运行本脚本
    时需要手动调整 REPO_ROOT 的 parents 索引(或直接置为父仓根路径)。

Usage (from skill-evolution-studio repo root):
    PYTHONIOENCODING=utf-8 python novel-fusion/docs/rules-json-patch/rollback_patch.py

Exit codes:
    0 - success
    1 - rules.json missing
    2 - no backup file found
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

# REPO_ROOT = parent repo (skill-evolution-studio) root, where .claude/rules.json lives.
# 脚本位于 novel-fusion/docs/rules-json-patch/;parents 计算从框架仓相对路径出发:
# parents[0] = rules-json-patch/, [1] = docs/, [2] = novel-fusion/,
# parents[3] = skill-evolution-studio/  ← repo root
# 注意:父仓原版 parents[7] 的偏移已不再适用;Phase 0 实施时由 executor 调整。
REPO_ROOT = Path(__file__).resolve().parents[3]
RULES_JSON = REPO_ROOT / ".claude" / "rules.json"

def main() -> int:
    if not RULES_JSON.exists():
        print(f"ERR: {RULES_JSON} not found", file=sys.stderr)
        return 1

    # Find most recent .bak.<ts>
    bak_files = sorted(RULES_JSON.parent.glob("rules.json.bak.*"), reverse=True)
    if not bak_files:
        print("ERR: no .bak files found; nothing to roll back", file=sys.stderr)
        return 2

    latest_bak = bak_files[0]
    print(f"restoring from: {latest_bak}")

    # Read both to verify diff
    current = json.loads(RULES_JSON.read_text(encoding="utf-8"))
    backup = json.loads(latest_bak.read_text(encoding="utf-8"))

    if current == backup:
        print("current rules.json already matches backup; nothing to do")
        return 0

    # Restore backup
    RULES_JSON.write_text(latest_bak.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"rolled back to {latest_bak.name}")

    # Clean up backup file
    latest_bak.unlink()
    print(f"removed backup {latest_bak.name}")

    print()
    print("verify with:")
    print("  PYTHONIOENCODING=utf-8 python scripts/check_all.py --root .")
    return 0


if __name__ == "__main__":
    sys.exit(main())
