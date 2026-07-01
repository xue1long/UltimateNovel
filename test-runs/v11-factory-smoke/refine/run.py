"""Refine 任务端到端冒烟测试(V1.1 新增)。

模拟:
  1. 用户输入 refine_request(docx_runtime_params)
  2. orchestrator 调 task_create.py 创 evolve-* 任务
  3. refine_agent 起草 ChangePlan(模拟,直接写 JSON)
  4. task_update.py stage=change_plan operator=refine_agent
  5. judge §8 acceptance_verify 校验(scripts/check_refine_metadata.py)
  6. executor 落地(模拟)
  7. task_update.py stage=execute_result operator=execute_agent
  8. task_archive.py 归档

通过标准:
  - 任务完整跑完 11 状态机流水线(pending → finished → archived)
  - change_plan.factory_metadata 完整
  - skill_repo/iterations/<id>/<task_id>/metadata.json 存在
  - evolution_log/<today>.jsonl 含 1 条记录
"""
from __future__ import annotations
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# 引入 scripts/
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import subprocess

ROOT = Path(__file__).resolve().parents[3]  # 仓库根(test-runs/v11-factory-smoke/refine/run.py 的 parents[3])
WORKSPACE = ROOT / ".workspaces" / "skill-evolution"
TASKS_DIR = WORKSPACE / "tasks"
SKILL_REPO = WORKSPACE / "skill_repo"
EVOLUTION_LOG = WORKSPACE / "evolution_log"


def run_cmd(cmd: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    """跑子进程,返回 (rc, stdout, stderr)。"""
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8",
        cwd=str(cwd or ROOT),
    )
    return proc.returncode, proc.stdout, proc.stderr


def now_iso() -> str:
    return datetime.now().isoformat()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    print("=" * 60)
    print("Refine 任务 e2e 冒烟测试(V1.1)")
    print("=" * 60)

    # ===== Step 1:准备 baseline =====
    print("\n[Step 1] 准备 baseline...")
    skill_id = f"docx_smoke_{int(time.time())}"  # timestamp 保证可重复跑
    raw_dir = SKILL_REPO / "raw" / skill_id
    raw_dir.mkdir(parents=True, exist_ok=True)

    md_path = raw_dir / "1.0.0.md"
    md_content = f"""---
skill_id: {skill_id}
version: 1.0.0
runtime_params:
  docx_table_density: 0.5
  retry_count: 1
---
"""
    md_path.write_text(md_content, encoding="utf-8")
    sha_path = raw_dir / "1.0.0.sha256"
    sha_path.write_text(sha256_file(md_path), encoding="utf-8")
    baseline_hash = f"sha256:{sha_path.read_text(encoding='utf-8').strip()}"
    print(f"  baseline 已创建:{md_path}")
    print(f"  baseline_hash: {baseline_hash[:32]}...")

    # ===== Step 2:task_create =====
    print("\n[Step 2] task_create 创建 Refine 任务...")
    context = {
        "factory_kind": "refine",
        "refine_baseline": {"hash": baseline_hash, "version": "1.0.0"},
        "skill_id": skill_id,
        "weekly_run_count": 100,
        "weekly_fail_rate": 0.20,
        "consecutive_same_error": 5,
        "current_quota": {"weekly_iteration_quota": 3, "monthly_cross_skill_quota": 2},
        "archive_anomaly": None,
        "trigger_source": "scheduled",
        "author": "monitor_agent",
    }
    context_path = WORKSPACE / "drafts" / "refine_smoke_context.json"
    context_path.parent.mkdir(parents=True, exist_ok=True)
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")

    rc, out, err = run_cmd([
        "python", "scripts/task_create.py",
        "--skill-id", skill_id,
        "--context", str(context_path),
    ])
    if rc != 0:
        print(f"FAIL: task_create failed: {err}")
        return 1

    # 从 stdout 提取 task_id
    task_id = None
    for line in out.splitlines():
        if "task_id" in line.lower() or "OK" in line:
            print(f"  {line.strip()}")
        if line.strip().startswith("evolve-"):
            task_id = line.strip()
    if not task_id:
        # 兜底:从 tasks/ 目录找最新文件
        task_files = sorted(TASKS_DIR.glob("evolve-*.json"), key=lambda p: p.stat().st_mtime)
        if task_files:
            task_id = task_files[-1].stem
            print(f"  从目录推断 task_id: {task_id}")
    if not task_id:
        print("FAIL: 无法确定 task_id")
        return 1
    print(f"  任务 ID:{task_id}")

    task_file = TASKS_DIR / f"{task_id}.json"
    task = json.loads(task_file.read_text(encoding="utf-8"))
    assert task["task_status"] == "pending", f"初始状态应为 pending,实际 {task['task_status']}"
    assert task["context"]["factory_kind"] == "refine"

    # ===== Step 3:refine_agent 起草 ChangePlan =====
    print("\n[Step 3] refine_agent 起草 ChangePlan...")
    change_plan_data = {
        "section": "runtime_params",
        "modify_action": "param_update",
        "riskSuggestion": "L1",
        "suggest_level": "L1",
        "is_cross_learn": False,
        "patch_ref": {"path": f"drafts/{task_id}.patch", "hash": "sha256:dummy"},
        "factory_metadata": {
            "kind": "refine",
            "baseline_hash": baseline_hash,
            "delta_scope": ["runtime_params.docx_table_density", "evolvable_section.retry_count"],
            "modified_params": {
                "docx_table_density": {"from": 0.5, "to": 0.7},
                "retry_count": {"from": 1, "to": 2},
            },
            "created_by": "refine_agent",
            "created_at": now_iso(),
        },
        "author": "refine_agent",
    }
    change_plan_path = WORKSPACE / "drafts" / f"{task_id}_change_plan.json"
    change_plan_path.write_text(json.dumps(change_plan_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # ===== Step 4:task_update stage=change_plan pending→analyzing operator=refine_agent =====
    print("\n[Step 4] task_update stage=change_plan pending→analyzing operator=refine_agent...")
    rc, out, err = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "change_plan", "analyzing", "refine_agent",
        "--data", str(change_plan_path),
        "--note", "Refine agent 进入 analyzing 阶段",
    ])
    if rc != 0:
        print(f"FAIL: task_update failed: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 4.5:analyzing→planned =====
    print("\n[Step 4.5] task_update analyzing→planned operator=refine_agent...")
    rc, out, err = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "change_plan", "planned", "refine_agent",
        "--data", str(change_plan_path),
        "--note", "Refine agent 完成 ChangePlan 起草",
    ])
    if rc != 0:
        print(f"FAIL: task_update failed: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 5:产物落 iterations/ =====
    print("\n[Step 5] 产物落 skill_repo/iterations/<id>/<task_id>/...")
    iter_dir = SKILL_REPO / "iterations" / skill_id / task_id
    iter_dir.mkdir(parents=True, exist_ok=True)
    (iter_dir / "1.0.0-1.0.1.md").write_text(md_content + "\n# Refined\n", encoding="utf-8")
    (iter_dir / "patch.diff").write_text("--- a\n+++ b\n", encoding="utf-8")
    (iter_dir / "metadata.json").write_text(
        json.dumps({
            "task_id": task_id,
            "factory_kind": "refine",
            "from_version": "1.0.0",
            "to_version": "1.0.1",
            "delta_scope": change_plan_data["factory_metadata"]["delta_scope"],
            "modified_params": change_plan_data["factory_metadata"]["modified_params"],
            "unit_tests": ["test_smoke_docx.py"],
            "perf_baseline": {"exec_time_ms": 234, "token_cost": 1500},
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"  产物已落:{iter_dir}")

    # ===== Step 6:校验 Refine metadata =====
    print("\n[Step 6] 校验 Refine metadata(check_refine_metadata.py)...")
    rc, out, err = run_cmd(["python", "scripts/check_refine_metadata.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_refine_metadata 失败: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 7:judge §8 + executor 落地 =====
    print("\n[Step 7] judge §8 acceptance_verify + executor 落地...")
    judge_data = {
        "version": "1.1.0",
        "task_id": task_id,
        "timestamp": now_iso(),
        "skill_id": skill_id,
        "section": "runtime_params",
        "level": "L1",
        "action": {"type": "param_update", "params": {}},
        "patch_ref": {"path": f"drafts/{task_id}.patch", "hash": "sha256:dummy"},
        "verification": {"rule": "l1_param_delta", "passed": True},
        "judge_ref": "judge_agent_v1",
        "status": "approved",
        "reject_reason": None,
        "evaluation_report": {
            "acceptance_passed": True,
            "factory_kind": "refine",
            "checked_rules": ["baseline_hash_match", "delta_scope_valid", "metadata_exists"],
            "metrics": {"exec_time_ms": 234, "token_cost": 1523, "memory_mb": 45, "error_rate": 0.02},
            "judge_signoff": "approved",
            "timestamp": now_iso(),
        },
    }
    judge_path = WORKSPACE / "drafts" / f"{task_id}_judge.json"
    judge_path.write_text(json.dumps(judge_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # 7.1 planned → judging
    rc, _, _ = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "judge_result", "judging", "judge_agent",
        "--data", str(judge_path),
        "--note", "七重审核 + §8 进行中",
    ])
    if rc != 0:
        print(f"FAIL: task_update judge_result→judging 失败")
        return 1

    # 7.2 judging → executing
    rc, _, _ = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "judge_result", "executing", "judge_agent",
        "--data", str(judge_path),
        "--note", "七重审核 + §8 通过",
    ])
    if rc != 0:
        print(f"FAIL: task_update judge_result→executing 失败")
        return 1

    # executor
    execute_data = {
        "status": "success",
        "git_commit_id": "abc1234",
        "before_hash": "sha256:old",
        "after_hash": "sha256:new",
        "core_body_touched": False,
        "wakeup_kind": "none",
        "trace_id": task_id,
        "author": "execute_agent",
    }
    execute_path = WORKSPACE / "drafts" / f"{task_id}_execute.json"
    execute_path.write_text(json.dumps(execute_data, ensure_ascii=False, indent=2), encoding="utf-8")
    # executing → finished
    rc, _, _ = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "execute_result", "finished", "execute_agent",
        "--data", str(execute_path),
        "--note", "L1 param_update 落地",
    ])
    if rc != 0:
        print(f"FAIL: task_update execute_result 失败")
        return 1

    # ===== Step 8:evolution_log 写入 =====
    print("\n[Step 8] evolution_log 写入...")
    EVOLUTION_LOG.mkdir(parents=True, exist_ok=True)
    log_entry = {
        "ts": now_iso(),
        "task_id": task_id,
        "factory_kind": "refine",
        "skill_id": skill_id,
        "level": "L1",
        "actor": "execute_agent",
        "event": "refine_finished",
        "track": "fault",
    }
    log_path = EVOLUTION_LOG / f"{datetime.now().strftime('%Y-%m-%d')}.fault.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    print(f"  已写入:{log_path}")

    # ===== Step 9:归档 =====
    print("\n[Step 9] task_archive 归档...")
    rc, out, err = run_cmd(["python", "scripts/task_archive.py", task_id])
    if rc != 0:
        print(f"FAIL: task_archive 失败: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== 校验 =====
    print("\n" + "=" * 60)
    print("校验通过标准")
    print("=" * 60)

    archive_file = WORKSPACE / "tasks" / "archive" / f"{task_id}.json"
    assert not task_file.exists(), f"原任务文件应已移走:{task_file}"
    assert archive_file.exists(), f"归档文件应存在:{archive_file}"

    archived = json.loads(archive_file.read_text(encoding="utf-8"))
    assert archived["task_status"] == "archived"

    iter_metadata = iter_dir / "metadata.json"
    assert iter_metadata.exists(), f"iterations/ metadata.json 应存在:{iter_metadata}"

    print(f"\n✓ Refine e2e 通过:")
    print(f"  - task_id: {task_id}")
    print(f"  - status: archived")
    print(f"  - iterations/ 产物: {iter_dir}")
    print(f"  - evolution_log: {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())