"""check_completion_evidence.py — 校验 execute_result 必须有 evidence 三件套。

[source: obra/superpowers@verification-before-completion] Iron Law #5:
NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE.

校验对象:execute_result JSON。当 result == "success" / "archive_wakeup_completed"
/ "awaiting_human" / "rollback" 任一"看起来完成"的状态时,必含 evidence 段三件套
(command_run / exit_code / timestamp),缺一即 FAIL。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# 视为"完成声明"的 result 取值(必须带证据)
COMPLETION_RESULTS = {"success", "archive_wakeup_completed", "awaiting_human", "rollback"}
# 同时把 graduated / locked 也算完成态(L2沙盒/L3灰度最终态)
COMPLETION_RESULTS |= {"graduated", "archived", "blocked"}
# blocked 单独列出 — blocked 必须有 reason,但豁免 evidence 三件套
EVIDENCE_EXEMPT = {"blocked", "schema_violation", "archive_wakeup_failed"}

ISO8601_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$"
)


def _parse_iso(ts):
    if not ISO8601_PATTERN.match(ts):
        return False
    try:
        normalized = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
        datetime.fromisoformat(normalized)
        return True
    except ValueError:
        return False


def _load(path):
    if path:
        p = Path(path)
        if not p.exists():
            print(f"[ERR] 文件不存在: {p}", file=sys.stderr)
            sys.exit(2)
        return json.loads(p.read_text(encoding="utf-8")), str(p)
    raw = sys.stdin.read()
    if not raw.strip():
        print("[ERR] stdin 为空", file=sys.stderr)
        sys.exit(2)
    return json.loads(raw), "<stdin>"


def validate(record):
    errors = []
    if not isinstance(record, dict):
        return [f"execute_result 顶层必须是 JSON object,实际是 {type(record).__name__}"]

    result = record.get("result")
    if result in EVIDENCE_EXEMPT:
        # blocked / schema_violation 不强制 evidence,但 reason 仍必填
        if not record.get("reject_reason") and not record.get("reason"):
            errors.append(
                f"result={result!r} 必须带 reject_reason 或 reason 字段"
            )
        return errors

    if result not in COMPLETION_RESULTS:
        # 非完成态不强求 evidence(如 executing / pending 都行)
        return errors

    ev = record.get("evidence")
    if not isinstance(ev, dict):
        errors.append(
            f"result={result!r} 是完成态声明,evidence 段必填(dict),目前缺失或非 dict"
        )
        return errors

    # 三件套校验
    cmd = ev.get("command_run")
    if not isinstance(cmd, str) or not cmd.strip():
        errors.append("evidence.command_run 必填且非空 string(本条消息亲跑的完整命令)")

    exit_code = ev.get("exit_code")
    if not isinstance(exit_code, int):
        errors.append(f"evidence.exit_code 必填且为 int,目前={exit_code!r}")

    ts = ev.get("timestamp")
    if not isinstance(ts, str) or not ts.strip():
        errors.append("evidence.timestamp 必填且非空 string")
    elif not _parse_iso(ts):
        errors.append(f"evidence.timestamp={ts!r} 不是合法 ISO8601")

    # 关联字段(可选但推荐):output_summary 必填
    summary = ev.get("output_summary")
    if summary is not None and not isinstance(summary, str):
        errors.append("evidence.output_summary 若存在必为 string")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 execute_result 必含 evidence 三件套")
    parser.add_argument("--path", help="execute_result JSON 文件路径;省略则读 stdin")
    args = parser.parse_args()

    if not args.path and sys.stdin.isatty():
        print("⊘ completion_evidence: 无 --path 且 stdin 为空;跳过")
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
        print(f"✗ completion_evidence 校验失败({source}):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"✓ completion_evidence 校验通过({source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
