"""task_create.py - 封装 MessageBus.create_task 的 CLI 入口。
单 Skill 串行校验 + frozen 状态检查 + 生成 task_id + 初始化 6 模块 + 写入 tasks 目录。
"""
from __future__ import annotations
import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

# 路径(与 message_bus.py 默认 store_path 对齐)
TASKS_DIR = Path(".workspaces/skill-evolution/tasks")
ARCHIVE_DIR = TASKS_DIR / "archive"
DRAFTS_DIR = Path(".workspaces/skill-evolution/drafts")
KNOWLEDGE_DIR = Path(".workspaces/skill-evolution/knowledge")
PROACTIVITY_DIR = Path(".workspaces/skill-evolution/proactivity")
FREEZE_FLAG = PROACTIVITY_DIR / "freeze.flag"

# running 状态集合(与 message_bus.py:113 一致)
RUNNING_STATES = frozenset({
    "pending", "analyzing", "planned", "judging", "executing", "observing",
})


def is_frozen():
    """检查 FREEZE_FLAG 是否存在。"""
    return FREEZE_FLAG.exists()


def list_running_tasks():
    """扫描 tasks/ 目录下所有非归档任务,返回进行中任务列表。"""
    if not TASKS_DIR.exists():
        return []
    tasks = []
    for task_file in TASKS_DIR.glob("evolve-*.json"):
        try:
            task = json.loads(task_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if task.get("task_status") in RUNNING_STATES:
            tasks.append(task)
    return tasks


def list_running_tasks_by_skill(skill_id):
    """按 skill_id 过滤进行中任务(单 Skill 串行校验用)。"""
    return [t for t in list_running_tasks() if t.get("skill_id") == skill_id]


def generate_task_id():
    """生成 evolve-YYYYMMDD-{uuid6} 格式 task_id。"""
    date_part = datetime.now().strftime("%Y%m%d")
    uuid_part = uuid.uuid4().hex[:6]
    return f"evolve-{date_part}-{uuid_part}"


def create_task(skill_id, context):
    """核心逻辑:单 Skill 串行校验 + frozen 校验 + 初始化 + 写盘。"""
    # frozen 校验
    if is_frozen():
        raise RuntimeError(
            f"全局冻结中(FREEZE_FLAG={FREEZE_FLAG}),禁止创建新任务"
        )

    # 单 Skill 串行校验
    running = list_running_tasks_by_skill(skill_id)
    if running:
        raise RuntimeError(
            f"技能[{skill_id}]存在进行中的进化任务({len(running)} 条),禁止并行创建"
        )

    # 生成 task_id
    task_id = generate_task_id()

    # 初始化 6 模块(context 由调用方注入;其余 4 模块 + audit_record 初始化)
    now = datetime.now().isoformat()
    task = {
        "task_id": task_id,
        "skill_id": skill_id,
        "task_status": "pending",
        "create_time": now,
        "update_time": now,
        "archive_time": None,
        "context": context,
        "change_plan": {},
        "judge_result": {},
        "execute_result": {},
        "audit_record": [
            {
                "stage": "init",
                "time": now,
                "status": "pending",
                "operator": "monitor_agent",
                "note": None,
            }
        ],
    }

    # 写盘
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    task_file = TASKS_DIR / f"{task_id}.json"
    task_file.write_text(
        json.dumps(task, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return task_id


def main():
    parser = argparse.ArgumentParser(
        description="创建新进化任务(封装 MessageBus.create_task)"
    )
    parser.add_argument("--skill-id", required=True, help="目标 Skill 标识")
    parser.add_argument(
        "--context", required=True,
        help="Context 数据 JSON 文件路径(包含 skill_level/weekly_run_count 等)"
    )
    args = parser.parse_args()

    try:
        # 加载 context JSON
        context_path = Path(args.context)
        if not context_path.exists():
            raise FileNotFoundError(f"context 文件不存在: {context_path}")
        context = json.loads(context_path.read_text(encoding="utf-8"))

        task_id = create_task(args.skill_id, context)
        print(task_id)
        return 0
    except (RuntimeError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
