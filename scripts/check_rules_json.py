"""check_rules_json.py — 校验 rules.json（基于 RULE-FILE-CONVENTION.md §1+§3+§4）。"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")

# 用户任务硬要求：至少含 pain / quota / stop_loss 三个块
REQUIRED_BLOCKS = ("pain", "quota", "stop_loss")

# --strict 模式必备块：RULE-FILE-CONVENTION.md §3 「必备字段清单（最少骨架）」
# 列出的全部 9 个数据块（不含 version；version 由 validate() 单独校验）。
# 来源：shared/RULE-FILE-CONVENTION.md §3 (lines 71-131 的 JSONC 示例) + §3.1 字段映射表。
#   - archive_wakeup              → §3 「Archive 唤醒阈值」         (RULE-FILE-CONVENTION.md §3 注释块 ③)
#   - skill_permission            → §3 「技能权限矩阵」             (RULE-FILE-CONVENTION.md §3 注释块 ④)
#   - l1_param_delta_max_pct      → §3 「L1 参数突变阈值」          (RULE-FILE-CONVENTION.md §3 注释块 ⑤)
#   - l3_admission                → §3 「L3 准入门槛」              (RULE-FILE-CONVENTION.md §3 注释块 ⑥)
#   - circuit_breaker_consecutive_failures → §3 「熔断」             (RULE-FILE-CONVENTION.md §3 注释块 ⑦)
#   - l3_canary                   → §3 「灰度配置」                 (RULE-FILE-CONVENTION.md §3 注释块 ⑧)
# 与 REQUIRED_BLOCKS 三个最小骨架块合在一起，构成本文档 §3 的「最少骨架」全集。
REQUIRED_BLOCKS_STRICT = (
    "pain",
    "archive_wakeup",
    "skill_permission",
    "quota",
    "l1_param_delta_max_pct",
    "l3_admission",
    "circuit_breaker_consecutive_failures",
    "l3_canary",
    "stop_loss",
    "pain_grade",  # V1.1 M4 PR#2 (ADR-014): monitor 疼痛分级阈值
    "auto_archive",  # V1.1 M5 PR#4 (ADR-016): auto_archive 阈值
)

# 兼容层:规范名 -> 合法历史 alias。
# 当 rules.json 用 alias 命名(老习惯)时,--strict 模式也通过。
# 不在本表中的 alias 一律不算通过,避免静默漂移。
_STRICT_ALIASES = {
    "skill_permission": ("skill_level",),                        # V1.0 旧名
    "l1_param_delta_max_pct": ("l1_param",),                      # V1.0 旧名
    "circuit_breaker_consecutive_failures": ("circuit_breaker",),# V1.0 旧名
}


def _resolve_default() -> Path:
    """默认路径解析（按优先级回退）：
      1. <root>/.claude/rules.json          （Claude Code 模式，项目内）
      2. <root>/rules.json                  （项目内根）
      3. <root>/shared/rules.json           （Mavis 旧项目结构）
      4. $HOME/.mavis/agents/skill-evolution-shared/rules.json  （Mavis 全局）
    优先从环境变量 SKILL_EVOLUTION_ROOT 推断 root；否则用当前工作目录。
    """
    # 1) 优先从环境变量取项目根
    root = os.environ.get("SKILL_EVOLUTION_ROOT")
    if not root:
        root = os.getcwd()
    root_path = Path(root)
    # 2) Claude Code 模式路径
    p = root_path / ".claude" / "rules.json"
    if p.exists():
        return p
    # 3) 项目根
    p = root_path / "rules.json"
    if p.exists():
        return p
    # 4) shared/ 内（Mavis 旧模式）
    p = root_path / "shared" / "rules.json"
    if p.exists():
        return p
    # 5) Mavis 全局路径兜底
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    if not home:
        home = str(Path.home())
    return Path(home) / ".mavis" / "agents" / "skill-evolution-shared" / "rules.json"


def validate(rules: object, strict: bool = False) -> list[str]:
    errors: list[str] = []
    if not isinstance(rules, dict):
        return [f"rules.json 顶层必须是 JSON object，实际是 {type(rules).__name__}"]

    # version 字段必填 + semver
    version = rules.get("version")
    if not isinstance(version, str):
        errors.append("version 字段必填（string）")
    elif not SEMVER_PATTERN.match(version):
        errors.append(f"version={version!r} 不是合法 semver（X.Y.Z）")

    # 最小骨架必备块（pain / quota / stop_loss）—— 任何模式都校验
    for block in REQUIRED_BLOCKS:
        if block not in rules:
            errors.append(f"缺少必备块: {block}")
        elif not isinstance(rules[block], dict):
            errors.append(f"块 {block} 必须是 JSON object")

    # --strict 模式：额外校验 RULE-FILE-CONVENTION.md §3 列出的全部数据块
    if strict:
        for block in REQUIRED_BLOCKS_STRICT:
            if block in REQUIRED_BLOCKS:
                # 已在上面以"缺少必备块"消息报过，避免重复
                continue
            # 优先规范名,fallback 到 alias(兼容 V1.0 旧命名习惯)
            if block in rules:
                actual_key = block
            else:
                aliases = _STRICT_ALIASES.get(block, ())
                matched = next((alias for alias in aliases if alias in rules), None)
                if matched is None:
                    errors.append(f"缺少 strict 必备块(或合法 alias): {block}")
                    continue
                actual_key = matched
            if not isinstance(rules[actual_key], dict) and not isinstance(rules[actual_key], (int, float)):
                # §3 中 block 类型有 object 和 number 两种；非 dict 且非 number 即非法
                errors.append(f"块 {block} 必须是 JSON object 或 number")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 ~/.mavis/agents/skill-evolution-shared/rules.json"
    )
    parser.add_argument(
        "--path",
        help="rules.json 路径；省略则用 $HOME/.mavis/agents/skill-evolution-shared/rules.json",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="严格模式：除默认 3 个最小骨架块外，额外校验 RULE-FILE-CONVENTION.md §3 列出的全部 11 个数据块(V1.1 M5 新增 auto_archive)",
    )
    args = parser.parse_args()

    rules_path = Path(args.path) if args.path else _resolve_default()

    if not rules_path.exists():
        print(f"⊘ rules.json 不存在，跳过: {rules_path}")
        print("  （此 checker 在 rules.json 缺失时**不报错**——按 Phase A1 约定）")
        return 0  # 不存在不报错

    try:
        rules = json.loads(rules_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"✗ rules.json 解析失败（{rules_path}）: {exc}", file=sys.stderr)
        return 1

    errors = validate(rules, strict=args.strict)
    if errors:
        print(f"✗ rules.json 校验失败（{rules_path}）：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    mode = "strict" if args.strict else "default"
    print(f"✓ rules.json 校验通过（{rules_path}, version={rules.get('version')}, mode={mode}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
