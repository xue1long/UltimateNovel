"""bus.py - 顶层入口 + 查询接口(list / get / by-skill / 配额统计 / 并发限流)。"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 共享路径常量与状态集合
sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_create import TASKS_DIR, ARCHIVE_DIR

# 默认并发上限(与 message_bus.py 默认 max_concurrent=3 对齐)
DEFAULT_MAX_CONCURRENT = 3

# running 状态集合
RUNNING_STATES = frozenset({
    "pending", "analyzing", "planned", "judging", "executing", "observing",
})

# executing + observing 状态集合(用于并发限流统计)
EXECUTING_STATES = frozenset({"executing", "observing"})

# 周/月配额统计的完成状态
COMPLETED_STATES_FOR_WEEKLY = frozenset({"finished", "rollback"})


def load_all_tasks(include_archive=False, tasks_dir: Path | None = None):
    """扫描 tasks/ 目录(可选包含 archive/)加载所有任务。"""
    tasks = []
    search_dirs = [tasks_dir or TASKS_DIR]
    if include_archive:
        search_dirs.append(ARCHIVE_DIR)
    for d in search_dirs:
        if not d.exists():
            continue
        for task_file in d.glob("evolve-*.json"):
            try:
                tasks.append(json.loads(task_file.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    return tasks


def get_current_concurrent(tasks=None):
    """当前 executing + observing 任务数。"""
    if tasks is None:
        tasks = load_all_tasks()
    return sum(1 for t in tasks if t.get("task_status") in EXECUTING_STATES)


def get_weekly_evolve_count(tasks=None):
    """本周(自然周)内 finished + rollback 任务数。"""
    if tasks is None:
        tasks = load_all_tasks(include_archive=True)
    now = datetime.now()
    week_start = now - timedelta(days=now.weekday())
    week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
    count = 0
    for t in tasks:
        try:
            create_time = datetime.fromisoformat(t["create_time"])
        except (KeyError, ValueError):
            continue
        if create_time >= week_start and t.get("task_status") in COMPLETED_STATES_FOR_WEEKLY:
            count += 1
    return count


def get_monthly_cross_learn_count(tasks=None):
    """本月(自然月)内 is_cross_learn=true 且 finished 任务数。"""
    if tasks is None:
        tasks = load_all_tasks(include_archive=True)
    now = datetime.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    count = 0
    for t in tasks:
        try:
            create_time = datetime.fromisoformat(t["create_time"])
        except (KeyError, ValueError):
            continue
        is_cross = t.get("change_plan", {}).get("is_cross_learn", False)
        if (create_time >= month_start
                and t.get("task_status") == "finished"
                and is_cross):
            count += 1
    return count


def cmd_list(_args):
    """列出所有非归档任务摘要。"""
    tasks = load_all_tasks()
    tasks.sort(key=lambda t: t.get("create_time", ""))
    for t in tasks:
        summary = {
            "task_id": t.get("task_id"),
            "skill_id": t.get("skill_id"),
            "task_status": t.get("task_status"),
            "create_time": t.get("create_time"),
            "update_time": t.get("update_time"),
        }
        print(json.dumps(summary, ensure_ascii=False))
    return 0


def cmd_get(args):
    """输出完整任务 JSON。"""
    task_file = TASKS_DIR / f"{args.task_id}.json"
    archive_file = ARCHIVE_DIR / f"{args.task_id}.json"
    if task_file.exists():
        sys.stdout.write(task_file.read_text(encoding="utf-8"))
        return 0
    if archive_file.exists():
        sys.stdout.write(archive_file.read_text(encoding="utf-8"))
        return 0
    print(f"FAIL: 任务不存在: {args.task_id}", file=sys.stderr)
    return 2


def cmd_by_skill(args):
    """列同 skill_id 的所有任务。"""
    tasks = load_all_tasks(include_archive=True)
    matched = [t for t in tasks if t.get("skill_id") == args.skill_id]
    matched.sort(key=lambda t: t.get("create_time", ""))
    for t in matched:
        summary = {
            "task_id": t.get("task_id"),
            "task_status": t.get("task_status"),
            "create_time": t.get("create_time"),
        }
        print(json.dumps(summary, ensure_ascii=False))
    return 0


def cmd_weekly_count(_args):
    """统计本周 finished + rollback。"""
    print(get_weekly_evolve_count())
    return 0


def cmd_monthly_cross_skill_count(_args):
    """统计本月 is_cross_learn=true 且 finished。"""
    print(get_monthly_cross_learn_count())
    return 0


def cmd_concurrent(_args):
    """当前 executing + observing 数。"""
    print(get_current_concurrent())
    return 0


def cmd_can_execute(args):
    """exit 0 if 并发 < max_concurrent, exit 2 if 不行。"""
    max_concurrent = args.max_concurrent
    current = get_current_concurrent()
    if current < max_concurrent:
        print(f"OK: concurrent={current} < max={max_concurrent}")
        return 0
    print(f"BLOCKED: concurrent={current} >= max={max_concurrent}",
          file=sys.stderr)
    return 2


def main():
    parser = argparse.ArgumentParser(
        description="Skill Evolution 总线查询 / 配额统计 / 并发限流 CLI"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="列出所有非归档任务摘要")
    subparsers.add_parser("weekly-count", help="统计本周 finished + rollback")
    subparsers.add_parser("monthly-cross-skill-count",
                          help="统计本月 is_cross_learn=true 且 finished")
    subparsers.add_parser("concurrent", help="当前 executing + observing 数")

    get_p = subparsers.add_parser("get", help="输出完整任务 JSON")
    get_p.add_argument("task_id")

    by_skill_p = subparsers.add_parser("by-skill", help="列同 skill_id 的所有任务")
    by_skill_p.add_argument("skill_id")

    can_exec_p = subparsers.add_parser("can-execute",
                                        help="exit 0 if 并发 < max, else 2")
    can_exec_p.add_argument("--max-concurrent", type=int,
                            default=DEFAULT_MAX_CONCURRENT,
                            help=f"并发上限(默认 {DEFAULT_MAX_CONCURRENT})")

    args = parser.parse_args()

    handlers = {
        "list": cmd_list,
        "get": cmd_get,
        "by-skill": cmd_by_skill,
        "weekly-count": cmd_weekly_count,
        "monthly-cross-skill-count": cmd_monthly_cross_skill_count,
        "concurrent": cmd_concurrent,
        "can-execute": cmd_can_execute,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return 1
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
