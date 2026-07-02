"""task_update.py - 封装 MessageBus.update_task_stage 的 CLI 入口(核心)。

强制 6 步流程:
  1. operator 合法校验
  2. stage 合法校验 + 模块所有权
  3. 加载任务 + 状态机校验
  4. 增量合并 stage_data
  5. 覆写 task_status + update_time
  6. 自动追加 audit_record

错误:
  - operator 非法 -> ValueError
  - stage 越权 -> PermissionError
  - 状态机非法 -> RuntimeError
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# 共享常量(与 state_machine.py 保持一致)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_machine import (
    CANONICAL_STATES,
    ALLOWED_FLOW,
    MODULE_OWNER,
    VALID_OPERATORS,
)
from task_create import TASKS_DIR

# 允许写入的 stage 模块清单(audit_record 与 task_status 由 bus 内部维护)
ALLOWED_STAGES = frozenset(MODULE_OWNER.keys())


def load_task(task_id):
    """加载任务详情;不存在则抛 FileNotFoundError。"""
    task_file = TASKS_DIR / f"{task_id}.json"
    if not task_file.exists():
        raise FileNotFoundError(f"任务不存在: {task_id}({task_file})")
    return json.loads(task_file.read_text(encoding="utf-8"))


def save_task(task):
    """持久化任务到 tasks/{task_id}.json。"""
    task_file = TASKS_DIR / f"{task['task_id']}.json"
    task_file.write_text(
        json.dumps(task, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def assert_valid_operator(operator):
    """步骤 1:operator 合法校验。"""
    if operator not in VALID_OPERATORS:
        raise ValueError(
            f"非法 operator: {operator!r}; "
            f"合法值 = {sorted(VALID_OPERATORS)}"
        )


def assert_module_ownership(stage, operator):
    """步骤 2:模块所有权校验。

    规则(V1.1.1 close-gap,per ADR-017):operator ∈ MODULE_OWNER[stage]
    (set-membership) 或 operator == "human" 才放行。MODULE_OWNER[stage]
    现在是 frozenset(可能多 owner),set-membership 判断兼容单元素与多元素。
    """
    if operator == "human":
        return  # human 通道可覆盖所有模块(L4 人工审批通道)
    if stage not in MODULE_OWNER:
        raise ValueError(
            f"非法 stage: {stage!r}; 合法值 = {sorted(ALLOWED_STAGES)}"
        )
    owners = MODULE_OWNER[stage]
    if operator not in owners:
        raise PermissionError(
            f"越权写入:stage={stage!r} 的合法写入方是 {sorted(owners)!r},"
            f"当前 operator={operator!r} 无权写入"
        )


def assert_valid_transition(current, new):
    """步骤 3:状态机合法流转校验。"""
    if current not in CANONICAL_STATES:
        raise RuntimeError(f"非法当前状态: {current!r}")
    if new not in CANONICAL_STATES:
        raise RuntimeError(f"非法目标状态: {new!r}")
    allowed = ALLOWED_FLOW.get(current, frozenset())
    if new not in allowed:
        raise RuntimeError(
            f"非法状态流转: {current} -> {new}; "
            f"合法下一态 = {sorted(allowed) if allowed else '终态(无 outbound)'}"
        )


def update_task_stage(task_id, stage, new_status, operator, stage_data, note=None):
    """核心逻辑:执行 6 步强制流程。"""
    # 步骤 1:operator 合法校验
    assert_valid_operator(operator)

    # 步骤 2:stage 合法校验 + 模块所有权
    assert_module_ownership(stage, operator)

    # 步骤 3:加载任务 + 状态机校验
    task = load_task(task_id)
    current_status = task["task_status"]
    assert_valid_transition(current_status, new_status)

    # 步骤 4:增量合并 stage_data(禁止覆盖)
    if stage not in task or not isinstance(task[stage], dict):
        task[stage] = {}
    task[stage].update(stage_data)

    # 步骤 5:覆写 task_status + update_time(不写 create_time)
    now = datetime.now().isoformat()
    task["task_status"] = new_status
    task["update_time"] = now

    # 步骤 6:自动追加 audit_record
    audit_entry = {
        "stage": stage,
        "time": now,
        "status": new_status,
        "operator": operator,
        "note": note,
    }
    task["audit_record"].append(audit_entry)

    # 持久化
    save_task(task)
    return task


def main():
    parser = argparse.ArgumentParser(
        description="更新任务阶段数据与状态(封装 MessageBus.update_task_stage)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    update_parser = subparsers.add_parser("update", help="更新任务阶段")
    update_parser.add_argument("task_id", help="任务 ID(evolve-YYYYMMDD-xxxxxx)")
    update_parser.add_argument(
        "stage", choices=sorted(ALLOWED_STAGES),
        help="目标模块(context/change_plan/judge_result/execute_result)"
    )
    update_parser.add_argument(
        "new_status", choices=sorted(CANONICAL_STATES),
        help="新的 task_status(必须在 ALLOWED_FLOW 内)"
    )
    update_parser.add_argument(
        "operator", choices=sorted(VALID_OPERATORS),
        help="操作方身份"
    )
    update_parser.add_argument(
        "--data", required=True,
        help="stage_data JSON 文件路径(增量合并,不覆盖)"
    )
    update_parser.add_argument(
        "--note", default=None,
        help="可选的 audit note(可机读简短说明)"
    )

    args = parser.parse_args()

    try:
        # 加载 stage_data
        data_path = Path(args.data)
        if not data_path.exists():
            raise FileNotFoundError(f"stage_data 文件不存在: {data_path}")
        stage_data = json.loads(data_path.read_text(encoding="utf-8"))
        if not isinstance(stage_data, dict):
            raise ValueError("stage_data 必须是 JSON object")

        task = update_task_stage(
            task_id=args.task_id,
            stage=args.stage,
            new_status=args.new_status,
            operator=args.operator,
            stage_data=stage_data,
            note=args.note,
        )
        print(f"OK: {task['task_id']} -> {task['task_status']}")
        return 0
    except (ValueError, PermissionError, RuntimeError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"FAIL: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
