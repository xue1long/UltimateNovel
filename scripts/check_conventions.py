"""check_conventions.py — 校验项目级约定（README / shared/ / .gitignore / rules.json 副本）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# README 必含章节
README_REQUIRED_SECTIONS = ("## 设计原则", "## 升级路径")

# shared/ 8 份契约
SHARED_REQUIRED = (
    "MESSAGE-BUS.md",
    "TASK-MESSAGE-SCHEMA.md",
    "JudgeResult.schema.md",
    "RULE-FILE-CONVENTION.md",
    "WORKFLOW.md",
    "ACCEPTANCE-CRITERIA.md",
    "message_bus.py",
    "GRAPHIFY-CONVENTION.md",
)

# .gitignore 必含条目
GITIGNORE_REQUIRED = ("graphify-out/",)


def _check_readme(path):
    errors = []
    if not path.exists():
        return [f"README.md 不存在: {path}"]
    text = path.read_text(encoding="utf-8")
    for sec in README_REQUIRED_SECTIONS:
        if sec not in text:
            errors.append(f"README.md 缺必含章节: {sec}")
    return errors


def _check_shared(root):
    errors = []
    shared = root / "shared"
    if not shared.exists():
        return [f"shared/ 目录不存在: {shared}"]
    for name in SHARED_REQUIRED:
        if not (shared / name).exists():
            errors.append(f"shared/ 缺契约文件: {name}")
    return errors


def _check_gitignore(root):
    errors = []
    gi = root / ".gitignore"
    if not gi.exists():
        return [".gitignore 不存在"]
    text = gi.read_text(encoding="utf-8")
    for token in GITIGNORE_REQUIRED:
        if token not in text:
            errors.append(f".gitignore 缺必含条目: {token}")
    return errors


def _check_rules_json_local(root):
    errors = []
    # 兼容三处位置：项目根 / shared/ (Mavis 旧) / .claude/ (Claude Code 新)
    for cand in (
        root / "rules.json",
        root / "shared" / "rules.json",
        root / ".claude" / "rules.json",
    ):
        if cand.exists():
            try:
                json.loads(cand.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"{cand} 不是合法 JSON: {exc}")
    return errors


def main():
    parser = argparse.ArgumentParser(description="校验项目级约定（README / shared/ / .gitignore / rules.json 副本）")
    parser.add_argument("--root", help="项目根路径；默认 = 当前工作目录", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"[ERR] 根路径不存在: {root}", file=sys.stderr)
        return 2

    all_errors = []
    all_errors.extend(_check_readme(root / "README.md"))
    all_errors.extend(_check_shared(root))
    all_errors.extend(_check_gitignore(root))
    all_errors.extend(_check_rules_json_local(root))

    if all_errors:
        print("✗ 项目约定校验失败：", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("✓ 项目约定校验通过（README/shared×8/.gitignore/rules.json 副本）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
