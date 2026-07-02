"""check_fusion_metadata.py — 校验 Fusion 任务的 source_skills + manifest_path。

V1.1 新增(详见 ADR-010 §"子字段挂载位置清单"):

对 factory_kind=fusion 的任务,校验:
  - context.source_skills 长度 ≥ 2
  - context.source_skills 中每个 skill_id 都存在 baseline(对 raw/ 或 iterations/)
  - change_plan.factory_metadata.kind == "fusion"
  - change_plan.factory_metadata.manifest_path 存在且指向真实文件
  - change_plan.factory_metadata.common_dependencies 是 array[string]
  - change_plan.is_cross_learn == true
  - change_plan.source_skill_id 存在
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bus import load_all_tasks, RUNNING_STATES  # noqa: E402
from factory_paths import SKILL_REPO_RAW_DIR, SKILL_REPO_ITERATIONS_DIR  # noqa: E402


def validate_fusion(task: dict) -> list[str]:
    """校验 Fusion 任务。"""
    errors = []
    task_id = task.get("task_id", "<unknown>")

    # context.source_skills 校验
    context = task.get("context", {})
    source_skills = context.get("source_skills", [])
    if not isinstance(source_skills, list) or len(source_skills) < 2:
        errors.append(f"source_skills 必须是长度 ≥ 2 的 array[string],实际为 {source_skills!r}")
        return errors

    # 检查每个 source_skill 是否存在 baseline
    for skill_id in source_skills:
        if not isinstance(skill_id, str) or not skill_id:
            errors.append(f"source_skills 包含非法元素: {skill_id!r}")
            continue
        raw_path = SKILL_REPO_RAW_DIR / skill_id
        iter_path = SKILL_REPO_ITERATIONS_DIR / skill_id
        if not raw_path.exists() and not iter_path.exists():
            errors.append(f"source_skills[{skill_id!r}] 既不在 raw/ 也不在 iterations/(无 baseline)")

    # change_plan 校验
    change_plan = task.get("change_plan", {})
    factory_metadata = change_plan.get("factory_metadata")

    if not factory_metadata:
        errors.append("change_plan.factory_metadata 缺失")
        return errors

    if factory_metadata.get("kind") != "fusion":
        errors.append(f"factory_metadata.kind 必须为 'fusion',实际为 {factory_metadata.get('kind')!r}")

    manifest_path_str = factory_metadata.get("manifest_path")
    if not manifest_path_str:
        errors.append("factory_metadata.manifest_path 必填")
    else:
        manifest_path = Path(manifest_path_str)
        if not manifest_path.exists():
            errors.append(f"factory_metadata.manifest_path 指向不存在的文件: {manifest_path_str!r}")

    common_deps = factory_metadata.get("common_dependencies")
    if not isinstance(common_deps, list):
        errors.append("factory_metadata.common_dependencies 必须是 array[string]")
    elif not all(isinstance(d, str) for d in common_deps):
        errors.append("factory_metadata.common_dependencies 元素必须全部是 string")

    # 顶层字段校验(沿用 V1.0 L3 借鉴约定)
    if not change_plan.get("is_cross_learn"):
        errors.append("Fusion 任务必须 is_cross_learn=true")

    source_skill_id = change_plan.get("source_skill_id")
    if not source_skill_id or source_skill_id not in source_skills:
        errors.append(
            f"change_plan.source_skill_id={source_skill_id!r} 必须在 source_skills {source_skills!r} 中"
        )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 Fusion 任务 source_skills + manifest_path(V1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    # V1.1.1 修:tasks 实际在 .workspaces/skill-evolution/tasks/
    tasks = load_all_tasks(include_archive=True, tasks_dir=root / ".workspaces" / "skill-evolution" / "tasks")
    # V1.1.1 修正:只校验已起草 ChangePlan 的 Fusion 任务(planned+)
    # (pending/analyzing 阶段 change_plan.factory_metadata 尚未填写,豁免)
    _POST_PLAN_STATES = frozenset({"planned", "judging", "executing", "observing"})
    fusion_tasks = [
        t for t in tasks
        if t.get("context", {}).get("factory_kind") == "fusion"
        and t.get("task_status") in _POST_PLAN_STATES
    ]

    if not fusion_tasks:
        print("PASS: 无 RUNNING 状态的 Fusion 任务,跳过校验")
        return 0

    all_errors: list[str] = []
    for task in fusion_tasks:
        errs = validate_fusion(task)
        for err in errs:
            all_errors.append(f"[{task.get('task_id', '<unknown>')}] {err}")

    if all_errors:
        print("FAIL: Fusion metadata 校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: Fusion metadata 校验通过({len(fusion_tasks)} 条 Fusion 任务)")
    return 0


if __name__ == "__main__":
    sys.exit(main())