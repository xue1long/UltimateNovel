"""check_skillopt_metadata.py — 校验 SkillOpt Trainer 任务的 change_plan.factory_metadata 完整性。

V1.1.1 新增(详见 ADR-018):

对 factory_kind=skillopt_train 的任务,校验 change_plan.factory_metadata 必填字段:
  - kind == "skillopt_train"
  - baseline_hash 格式 sha256:<64 hex chars>
  - skillopt_config_ref.config_path 必填 + 任务创建时文件须存在
  - training_params.max_wall_time_sec 必填 + ≤ rules 上限
  - validation_gate.min_improvement_pct ≥ 0
  - output_targets.skill_md_path 必填 + 必须在 skill_repo/trained/ 下
  - core_body_protected == true
  - created_by in {"trainer_agent", "analyze_agent", "human"}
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

# factory_paths 在 .workspaces/ 下,统一以 "skill_repo/trained/" 串判断归属
TRAINED_PATH_MARKER = "skill_repo/trained/"


def _load_rules_snapshot() -> dict:
    """加载 .claude/rules.json 的 skillopt_train 配置(容错:加载失败返回空 dict)。"""
    rules_path = Path(".claude/rules.json")
    if not rules_path.exists():
        return {}
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
        return data.get("evolution_factory", {}).get("skillopt_train", {})
    except (json.JSONDecodeError, OSError):
        return {}


def validate_skillopt_metadata(metadata: dict, rules: dict) -> list[str]:
    """校验 SkillOpt Trainer factory_metadata 必填字段。"""
    errors: list[str] = []

    # 1. kind 字面量
    kind = metadata.get("kind")
    if kind != "skillopt_train":
        errors.append(f"factory_metadata.kind 必须为 'skillopt_train',实际为 {kind!r}")
        # 后续字段无意义,直接返回
        return errors

    # 2. baseline_hash
    baseline_hash = metadata.get("baseline_hash")
    if not baseline_hash:
        errors.append("factory_metadata.baseline_hash 必填")
    elif not SHA256_PATTERN.match(baseline_hash):
        errors.append(
            f"factory_metadata.baseline_hash 格式错误: {baseline_hash!r}"
            f"(应为 sha256:<64 hex>)"
        )

    # 3. skillopt_config_ref
    cfg_ref = metadata.get("skillopt_config_ref")
    if not isinstance(cfg_ref, dict):
        errors.append("factory_metadata.skillopt_config_ref 必填(对象)")
    else:
        cfg_path = cfg_ref.get("config_path")
        if not cfg_path:
            errors.append("factory_metadata.skillopt_config_ref.config_path 必填")
        elif not Path(cfg_path).exists():
            errors.append(
                f"factory_metadata.skillopt_config_ref.config_path 指向不存在的文件: {cfg_path!r}"
            )
        backend = cfg_ref.get("backend")
        if not backend:
            errors.append("factory_metadata.skillopt_config_ref.backend 必填")
        elif rules.get("allowed_backends") and backend not in rules["allowed_backends"]:
            errors.append(
                f"factory_metadata.skillopt_config_ref.backend={backend!r} "
                f"不在 rules.allowed_backends 白名单中"
            )
        elif rules.get("forbidden_backends") and backend in rules["forbidden_backends"]:
            errors.append(
                f"factory_metadata.skillopt_config_ref.backend={backend!r} "
                f"命中 rules.forbidden_backends 黑名单"
            )

    # 4. training_params
    tp = metadata.get("training_params")
    if not isinstance(tp, dict):
        errors.append("factory_metadata.training_params 必填(对象)")
    else:
        max_wall = tp.get("max_wall_time_sec")
        if not isinstance(max_wall, (int, float)) or max_wall <= 0:
            errors.append(
                f"factory_metadata.training_params.max_wall_time_sec 必填且 > 0,实际为 {max_wall!r}"
            )
        elif rules.get("max_wall_time_sec") and max_wall > rules["max_wall_time_sec"]:
            errors.append(
                f"factory_metadata.training_params.max_wall_time_sec={max_wall} "
                f"超过 rules.evolution_factory.skillopt_train.max_wall_time_sec={rules['max_wall_time_sec']}"
            )

    # 5. validation_gate
    vg = metadata.get("validation_gate")
    if not isinstance(vg, dict):
        errors.append("factory_metadata.validation_gate 必填(对象)")
    else:
        min_imp = vg.get("min_improvement_pct")
        if min_imp is None:
            errors.append("factory_metadata.validation_gate.min_improvement_pct 必填")
        elif not isinstance(min_imp, (int, float)) or min_imp < 0:
            errors.append(
                f"factory_metadata.validation_gate.min_improvement_pct 必填且 ≥ 0,实际为 {min_imp!r}"
            )

    # 6. output_targets.skill_md_path 必须在 skill_repo/trained/ 下
    targets = metadata.get("output_targets")
    if not isinstance(targets, dict):
        errors.append("factory_metadata.output_targets 必填(对象)")
    else:
        skill_md = targets.get("skill_md_path", "")
        if not skill_md:
            errors.append("factory_metadata.output_targets.skill_md_path 必填")
        elif TRAINED_PATH_MARKER not in skill_md.replace("\\", "/"):
            errors.append(
                f"factory_metadata.output_targets.skill_md_path 必须在 skill_repo/trained/ 下,"
                f"实际为 {skill_md!r}"
            )

    # 7. core_body_protected 必须为 true
    if metadata.get("core_body_protected") is not True:
        errors.append("factory_metadata.core_body_protected 必须为 true")

    # 8. created_by 白名单
    created_by = metadata.get("created_by")
    if created_by not in {"trainer_agent", "analyze_agent", "human"}:
        errors.append(
            f"factory_metadata.created_by 必须是 trainer_agent/analyze_agent/human,"
            f"实际为 {created_by!r}"
        )

    # 9. created_at ISO8601
    created_at = metadata.get("created_at")
    if not created_at:
        errors.append("factory_metadata.created_at 必填")
    elif not ISO8601_PATTERN.match(created_at):
        errors.append(f"factory_metadata.created_at 不是合法 ISO8601: {created_at!r}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 SkillOpt Trainer 任务 factory_metadata 完整性(V1.1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    # V1.1.1 修:tasks 实际在 .workspaces/skill-evolution/tasks/
    tasks = load_all_tasks(include_archive=True, tasks_dir=root / ".workspaces" / "skill-evolution" / "tasks")

    # V1.1.1:只校验已起草 ChangePlan 的 skillopt_train 任务(planned+,放过 pending/analyzing)
    _POST_PLAN_STATES = frozenset({"planned", "judging", "executing", "observing"})
    trainer_tasks = [
        t for t in tasks
        if t.get("context", {}).get("factory_kind") == "skillopt_train"
        and t.get("task_status") in _POST_PLAN_STATES
    ]

    if not trainer_tasks:
        print("PASS: 无 RUNNING 状态的 SkillOpt Trainer 任务,跳过校验")
        return 0

    rules = _load_rules_snapshot()
    all_errors: list[str] = []
    for task in trainer_tasks:
        task_id = task.get("task_id", "<unknown>")
        change_plan = task.get("change_plan", {})
        factory_metadata = change_plan.get("factory_metadata")

        if not factory_metadata:
            all_errors.append(
                f"[{task_id}] factory_kind=skillopt_train 但 change_plan.factory_metadata 缺失"
            )
            continue

        errs = validate_skillopt_metadata(factory_metadata, rules)
        for err in errs:
            all_errors.append(f"[{task_id}] {err}")

    if all_errors:
        print("FAIL: SkillOpt Trainer metadata 校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"PASS: SkillOpt Trainer metadata 校验通过"
        f"({len(trainer_tasks)} 条 skillopt_train 任务)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
