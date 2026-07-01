"""task_archive.py - 封装 MessageBus.archive_task 的 CLI 入口。
校验 task_status in {finished, rejected, rollback} 后移动文件到 archive/。
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# 共享路径常量
sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_create import TASKS_DIR, ARCHIVE_DIR

# 可归档状态集合(与 message_bus.py:171 一致)
ARCHIVEABLE_STATES = frozenset({"finished", "rejected", "rollback"})


def archive_task(task_id):
    """核心逻辑:校验状态 + 移动文件 + 写 archive_time + 追加 audit_record。"""
    task_file = TASKS_DIR / f"{task_id}.json"
    if not task_file.exists():
        raise FileNotFoundError(f"任务不存在: {task_id}({task_file})")

    task = json.loads(task_file.read_text(encoding="utf-8"))
    current_status = task.get("task_status")
    if current_status not in ARCHIVEABLE_STATES:
        raise RuntimeError(
            f"任务状态 {current_status!r} 不可归档;"
            f"合法状态 = {sorted(ARCHIVEABLE_STATES)}"
        )

    # 覆写 archive_time + 追加 audit_record
    now = datetime.now().isoformat()
    task["archive_time"] = now
    task["task_status"] = "archived"
    task["update_time"] = now
    task["audit_record"].append({
        "stage": "archive",
        "time": now,
        "status": "archived",
        "operator": "audit_agent",
        "note": None,
    })

    # 移动文件
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    target_file = ARCHIVE_DIR / f"{task_id}.json"
    target_file.write_text(
        json.dumps(task, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    task_file.unlink()
    return target_file


def main():
    parser = argparse.ArgumentParser(
        description="归档已完成任务(封装 MessageBus.archive_task)"
    )
    parser.add_argument("task_id", help="任务 ID(evolve-YYYYMMDD-xxxxxx)")
    args = parser.parse_args()

    try:
        target = archive_task(args.task_id)
        print(f"OK: archived -> {target}")
        return 0
    except (FileNotFoundError, RuntimeError) as e:
        print(f"FAIL: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
