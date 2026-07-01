"""task_freeze.py - 全局冻结 / 解冻 CLI(封装 MessageBus.freeze_all + is_frozen)。
freeze 写 FREEZE_FLAG + 写全局 audit log;
unfreeze 删 FREEZE_FLAG;
check 退出码:0=未冻结, 2=已冻结。
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# 共享路径常量
sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_create import PROACTIVITY_DIR, FREEZE_FLAG, TASKS_DIR

# 全局审计日志(独立于单任务 audit_record)
GLOBAL_AUDIT_LOG = PROACTIVITY_DIR / "global_audit.jsonl"


def is_frozen():
    """检查 FREEZE_FLAG 是否存在。"""
    return FREEZE_FLAG.exists()


def write_global_audit(entry):
    """追加一条全局审计记录到 global_audit.jsonl。"""
    PROACTIVITY_DIR.mkdir(parents=True, exist_ok=True)
    with GLOBAL_AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def freeze_all(reason, operator):
    """核心逻辑:写 FREEZE_FLAG + 写全局 audit log + 给所有 running 任务追加 freeze 记录。"""
    PROACTIVITY_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat()
    freeze_data = {
        "frozen": True,
        "reason": reason,
        "operator": operator,
        "frozen_at": now,
    }
    FREEZE_FLAG.write_text(
        json.dumps(freeze_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 写全局审计
    write_global_audit({
        "stage": "freeze",
        "time": now,
        "status": "frozen",
        "operator": operator,
        "note": reason,
    })

    # 给所有 running 任务追加 freeze audit_record
    if TASKS_DIR.exists():
        for task_file in TASKS_DIR.glob("evolve-*.json"):
            try:
                task = json.loads(task_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            task.setdefault("audit_record", []).append({
                "stage": "freeze",
                "time": now,
                "status": task.get("task_status", "unknown"),
                "operator": operator,
                "note": f"global_freeze: {reason}",
            })
            task_file.write_text(
                json.dumps(task, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    return FREEZE_FLAG


def unfreeze(operator):
    """核心逻辑:删 FREEZE_FLAG + 写全局 audit log。"""
    if not FREEZE_FLAG.exists():
        raise FileNotFoundError(f"未冻结:FREEZE_FLAG 不存在({FREEZE_FLAG})")
    FREEZE_FLAG.unlink()

    now = datetime.now().isoformat()
    write_global_audit({
        "stage": "unfreeze",
        "time": now,
        "status": "unfrozen",
        "operator": operator,
        "note": None,
    })


def main():
    parser = argparse.ArgumentParser(
        description="全局冻结 / 解冻(封装 MessageBus.freeze_all + is_frozen)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    freeze_parser = subparsers.add_parser("freeze", help="触发全局冻结")
    freeze_parser.add_argument("--reason", required=True, help="冻结原因")
    freeze_parser.add_argument("--operator", required=True,
                              choices=["monitor_agent", "analyze_agent", "judge_agent",
                                       "execute_agent", "audit_agent", "human"],
                              help="触发方身份")

    unfreeze_parser = subparsers.add_parser("unfreeze", help="解除全局冻结")
    unfreeze_parser.add_argument("--operator", required=True,
                                choices=["monitor_agent", "analyze_agent", "judge_agent",
                                         "execute_agent", "audit_agent", "human"],
                                help="解冻方身份")

    subparsers.add_parser("check", help="检查冻结状态(exit 0=未冻结, 2=已冻结)")

    args = parser.parse_args()

    try:
        if args.command == "freeze":
            flag = freeze_all(args.reason, args.operator)
            print(f"OK: frozen -> {flag}")
            return 0
        elif args.command == "unfreeze":
            unfreeze(args.operator)
            print("OK: unfrozen")
            return 0
        elif args.command == "check":
            if is_frozen():
                print("FROZEN", file=sys.stderr)
                return 2
            print("NOT_FROZEN")
            return 0
    except (FileNotFoundError, OSError) as e:
        print(f"FAIL: {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
