"""check_red_phase.py — 校验 iterations/<skill>/<task>/metadata.json 必含 RED 阶段证据。

[source: obra/superpowers@test-driven-development] RED-GREEN-REFACTOR 第一段:
先落 failing test 再写 patch。

校验对象:`skill_repo/iterations/<skill>/<task_id>/metadata.json`。L1+ 落地前
预测试状态必为 failing(且带 exit_code != 0 + failure_line)。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable

# 必须走 RED 阶段的 modify_action 取值
RED_REQUIRED_ACTIONS = {"param_update", "rule_append", "skill_absorb", "cross_skill_absorb"}


def _load(path):
    p = Path(path)
    if not p.exists():
        print(f"[ERR] 文件不存在: {p}", file=sys.stderr)
        sys.exit(2)
    return json.loads(p.read_text(encoding="utf-8")), str(p)


def _iter_metadata_files(root: Path) -> Iterable[Path]:
    """扫描 skill_repo/iterations/ 下所有 metadata.json"""
    base = root / ".workspaces" / "skill-evolution" / "skill_repo" / "iterations"
    if not base.exists():
        return []
    yield from base.rglob("metadata.json")


def validate(meta):
    errors = []
    if not isinstance(meta, dict):
        return [f"metadata 顶层必须是 JSON object,实际是 {type(meta).__name__}"]

    modify_action = meta.get("modify_action")
    if modify_action not in RED_REQUIRED_ACTIONS:
        return errors  # 非 patch 类,豁免

    pre = meta.get("pre_test_status")
    if pre != "failing":
        errors.append(
            f"modify_action={modify_action!r} 必须先写 failing 测试,"
            f"metadata.pre_test_status 应为 'failing',目前={pre!r}"
        )

    pre_evidence = meta.get("pre_test_evidence")
    if not isinstance(pre_evidence, dict):
        errors.append("metadata.pre_test_evidence 必填(dict)且非空")
        return errors
    if not pre_evidence:
        errors.append("metadata.pre_test_evidence 不可为空 dict")
        return errors

    # 必含字段:command / exit_code / failure_line
    if not pre_evidence.get("command"):
        errors.append("pre_test_evidence.command 必填(red 阶段跑的 failing test 命令)")

    exit_code = pre_evidence.get("exit_code")
    if not isinstance(exit_code, int):
        errors.append(f"pre_test_evidence.exit_code 必填且为 int,目前={exit_code!r}")
    elif exit_code == 0:
        errors.append(
            f"pre_test_evidence.exit_code={exit_code} 表示红阶段测试已通过 — "
            "这不是 failing 测试,请重写 RED 阶段证据"
        )

    if not pre_evidence.get("failure_line"):
        errors.append("pre_test_evidence.failure_line 必填(失败的具体行号或断言)")

    # 时间戳要求(可选,但推荐)
    ts = pre_evidence.get("timestamp")
    if ts and not isinstance(ts, str):
        errors.append("pre_test_evidence.timestamp 若存在必为 string")

    return errors


def run_root_scan(root: Path) -> int:
    """root-aware 模式:扫 skill_repo/iterations/ 下所有 metadata.json"""
    files = list(_iter_metadata_files(root))
    if not files:
        print("⊘ red_phase: 未发现 iterations/ 下的 metadata.json;跳过")
        return 0
    failed = 0
    for p in files:
        try:
            record, _ = _load(str(p))
        except (SystemExit, json.JSONDecodeError) as exc:
            print(f"  ✗ {p.relative_to(root)}: 解析失败 — {exc}")
            failed += 1
            continue
        errors = validate(record)
        if errors:
            print(f"  ✗ {p.relative_to(root)}:", file=sys.stderr)
            for err in errors:
                print(f"    - {err}", file=sys.stderr)
            failed += 1
        else:
            print(f"  ✓ {p.relative_to(root)}")
    if failed:
        print(f"✗ red_phase: {failed}/{len(files)} metadata.json 缺 RED 证据", file=sys.stderr)
        return 1
    print(f"✓ red_phase: {len(files)}/{len(files)} metadata.json 含 RED 证据")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 iterations metadata.json 必含 RED 阶段证据")
    parser.add_argument("--root", help="项目根路径;root-aware 模式扫 iterations/")
    parser.add_argument("--path", help="单文件 metadata.json 路径")
    args = parser.parse_args()

    if args.root:
        root = Path(args.root).resolve()
        if not root.exists():
            print(f"[ERR] --root 路径不存在: {root}", file=sys.stderr)
            return 2
        return run_root_scan(root)

    if args.path:
        try:
            record, source = _load(args.path)
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            print(f"[ERR] 读取失败: {exc}", file=sys.stderr)
            return 2
        errors = validate(record)
        if errors:
            print(f"✗ red_phase 校验失败({source}):", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"✓ red_phase 校验通过({source})")
        return 0

    if sys.stdin.isatty():
        print("⊘ red_phase: 无 --root 且无 --path 且 stdin 为空;跳过")
        return 0
    raw = sys.stdin.read()
    if not raw.strip():
        print("⊘ red_phase: stdin 为空;跳过")
        return 0
    record = json.loads(raw)
    errors = validate(record)
    if errors:
        print("✗ red_phase 校验失败(stdin):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("✓ red_phase 校验通过(stdin)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
