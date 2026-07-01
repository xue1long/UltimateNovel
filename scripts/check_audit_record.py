"""check_audit_record.py — 校验 audit_record 字段（基于 TASK-MESSAGE-SCHEMA.md §6）。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# TASK-MESSAGE-SCHEMA.md §6 Operator 枚举（含 human — L4 人工通道）
VALID_OPERATORS = {
    "monitor_agent",
    "analyze_agent",
    "judge_agent",
    "execute_agent",
    "audit_agent",
    "human",
}

# TASK-MESSAGE-SCHEMA.md §1.3 状态枚举（11 个）
VALID_STATUSES = {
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

# ISO8601 粗匹配；精确解析交给 datetime.fromisoformat
ISO8601_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$"
)


def _parse_iso(ts: str) -> bool:
    if not ISO8601_PATTERN.match(ts):
        return False
    try:
        # Python 3.10 不直接支持 "Z" → 替换为 +00:00
        normalized = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
        datetime.fromisoformat(normalized)
        return True
    except ValueError:
        return False


def _load(path: str | None) -> tuple[object, str]:
    if path:
        p = Path(path)
        if not p.exists():
            print(f"[ERR] 文件不存在: {p}", file=sys.stderr)
            sys.exit(2)
        try:
            return json.loads(p.read_text(encoding="utf-8")), str(p)
        except json.JSONDecodeError as exc:
            print(f"[ERR] JSON 解析失败 ({p}): {exc}", file=sys.stderr)
            sys.exit(2)
    raw = sys.stdin.read()
    if not raw.strip():
        print("[ERR] stdin 为空", file=sys.stderr)
        sys.exit(2)
    try:
        return json.loads(raw), "<stdin>"
    except json.JSONDecodeError as exc:
        print(f"[ERR] stdin JSON 解析失败: {exc}", file=sys.stderr)
        sys.exit(2)


def validate(record: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return [f"audit_record 顶层必须是 JSON object，实际是 {type(record).__name__}"]

    # operator 必填 + 枚举
    op = record.get("operator")
    if op is None:
        errors.append("operator 字段必填")
    elif op not in VALID_OPERATORS:
        errors.append(
            f"operator={op!r} 不在合法集合 {sorted(VALID_OPERATORS)}"
        )

    # task_id 必填
    tid = record.get("task_id")
    if not isinstance(tid, str) or not tid.strip():
        errors.append("task_id 必填且非空 string")
    elif not tid.startswith("evolve-"):
        errors.append(
            f"task_id={tid!r} 应以 'evolve-' 开头（MESSAGE-BUS.md §2 约束 #6）"
        )

    # timestamp 必填 + 合法 ISO
    ts = record.get("timestamp")
    if not isinstance(ts, str) or not ts.strip():
        errors.append("timestamp 必填且非空 string")
    elif not _parse_iso(ts):
        errors.append(f"timestamp={ts!r} 不是合法 ISO8601")

    # stage 必填（TASK-MESSAGE-SCHEMA.md §6.1）
    stage = record.get("stage")
    if not isinstance(stage, str) or not stage.strip():
        errors.append("stage 必填且非空 string")

    # status 必填（流转到的 task_status 当前值）
    status = record.get("status")
    if status is None:
        errors.append("status 必填")
    elif not isinstance(status, str) or status not in VALID_STATUSES:
        errors.append(
            f"status={status!r} 不在合法 task_status 集合 {sorted(VALID_STATUSES)}"
        )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 audit_record 字段")
    parser.add_argument("--path", help="audit_record JSON 文件路径；省略则读 stdin")
    args = parser.parse_args()


    if not args.path and sys.stdin.isatty():
        print("⊘ audit_record: 无 --path 且 stdin 为空；跳过（待提供 fixture）")
        return 0
    try:
        record, source = _load(args.path)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] 读取失败: {exc}", file=sys.stderr)
        return 2

    errors = validate(record)
    if errors:
        print(f"✗ audit_record 校验失败（{source}）：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ audit_record 校验通过（{source}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
