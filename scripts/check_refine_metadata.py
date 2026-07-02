"""check_refine_metadata.py — 校验 Refine 任务的 change_plan.factory_metadata 完整性。

V1.1 新增(详见 ADR-010 §"子字段挂载位置清单"):

对 factory_kind=refine 的任务,校验 change_plan.factory_metadata 必填字段:
  - kind == "refine"
  - baseline_hash 存在且格式 sha256:<64 hex chars>
  - delta_scope 非空 array
  - created_by in {"refine_agent", "analyze_agent", "human"}
  - created_at 是合法 ISO8601 时间戳
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

# 导入 bus + factory_paths 复用
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bus import load_all_tasks, RUNNING_STATES  # noqa: E402

SHA256_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")
ISO8601_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$")


def validate_factory_metadata(metadata: dict) -> list[str]:
    """校验 Refine factory_metadata 必填字段。"""
    errors = []

    kind = metadata.get("kind")
    if kind != "refine":
        errors.append(f"factory_metadata.kind 必须为 'refine',实际为 {kind!r}")

    baseline_hash = metadata.get("baseline_hash")
    if not baseline_hash:
        errors.append("factory_metadata.baseline_hash 必填")
    elif not SHA256_PATTERN.match(baseline_hash):
        errors.append(f"factory_metadata.baseline_hash 格式错误: {baseline_hash!r}(应为 sha256:<64 hex>)")

    delta_scope = metadata.get("delta_scope")
    if not isinstance(delta_scope, list) or len(delta_scope) == 0:
        errors.append("factory_metadata.delta_scope 必须是非空 array[string]")
    elif not all(isinstance(s, str) and s for s in delta_scope):
        errors.append("factory_metadata.delta_scope 必须是 array[string],元素非空")

    created_by = metadata.get("created_by")
    if created_by not in {"refine_agent", "analyze_agent", "human"}:
        errors.append(f"factory_metadata.created_by 必须是 refine_agent/analyze_agent/human,实际为 {created_by!r}")

    created_at = metadata.get("created_at")
    if not created_at:
        errors.append("factory_metadata.created_at 必填")
    elif not ISO8601_PATTERN.match(created_at):
        errors.append(f"factory_metadata.created_at 不是合法 ISO8601: {created_at!r}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 Refine 任务 factory_metadata 完整性(V1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    # V1.1.1 修:tasks 实际在 .workspaces/skill-evolution/tasks/;root/"tasks" 是 V1.0 旧路径
    tasks = load_all_tasks(include_archive=True, tasks_dir=root / ".workspaces" / "skill-evolution" / "tasks")
    # V1.1.1 修正:只校验已起草 ChangePlan 的 Refine 任务(planned+judging+executing+observing)
    # (pending/analyzing 阶段 change_plan.factory_metadata 尚未填写,豁免)
    _POST_PLAN_STATES = frozenset({"planned", "judging", "executing", "observing"})
    refine_tasks = [
        t for t in tasks
        if t.get("context", {}).get("factory_kind") == "refine"
        and t.get("task_status") in _POST_PLAN_STATES
    ]

    if not refine_tasks:
        print("PASS: 无 RUNNING 状态的 Refine 任务,跳过校验")
        return 0

    all_errors: list[str] = []
    for task in refine_tasks:
        task_id = task.get("task_id", "<unknown>")
        change_plan = task.get("change_plan", {})
        factory_metadata = change_plan.get("factory_metadata")

        if not factory_metadata:
            all_errors.append(f"[{task_id}] factory_kind=refine 但 change_plan.factory_metadata 缺失")
            continue

        errs = validate_factory_metadata(factory_metadata)
        for err in errs:
            all_errors.append(f"[{task_id}] {err}")

    if all_errors:
        print("FAIL: Refine metadata 校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: Refine metadata 校验通过({len(refine_tasks)} 条 Refine 任务)")
    return 0


if __name__ == "__main__":
    sys.exit(main())