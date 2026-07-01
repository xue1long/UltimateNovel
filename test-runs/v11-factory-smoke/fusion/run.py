"""Fusion 任务端到端冒烟测试(V1.1 新增)。

模拟:
  1. 用户输入 fusion_request(把 pdf_smoke_A + docx_smoke_B 融合)
  2. orchestrator 调 task_create.py 创 evolve-* 任务(context.source_skills)
  3. fusion_agent 起草 ChangePlan(cross_skill_absorb + manifest_path)
  4. task_update.py stage=change_plan operator=fusion_agent
  5. 产物落 skill_repo/fused/<merged_skill>/<task_id>/{merged.md, manifest.md, metadata.json}
  6. judge §8 acceptance_verify(检查 source_skills ≥ 2 + manifest_path 真实)
  7. executor 落地(L3 借鉴通道)
  8. evolution_log 写入
  9. task_archive 归档

通过标准:
  - 任务完整跑完 11 状态机流水线
  - change_plan.factory_metadata.kind = "fusion"
  - change_plan.is_cross_learn = true
  - skill_repo/fused/<merged_skill>/<task_id>/{manifest.md, metadata.json} 存在
  - check_fusion_metadata.py PASS
"""
from __future__ import annotations
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKSPACE = ROOT / ".workspaces" / "skill-evolution"
TASKS_DIR = WORKSPACE / "tasks"
SKILL_REPO = WORKSPACE / "skill_repo"
EVOLUTION_LOG = WORKSPACE / "evolution_log"


def run_cmd(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    return proc.returncode, proc.stdout, proc.stderr


def now_iso():
    return datetime.now().isoformat()


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    print("=" * 60)
    print("Fusion 任务 e2e 冒烟测试(V1.1)")
    print("=" * 60)

    # ===== Step 1:准备 2 个 source_skill baseline =====
    print("\n[Step 1] 准备 2 个 source_skill baseline...")
    ts = int(time.time())
    source_skills = [f"pdf_smoke_{ts}", f"docx_smoke_{ts}"]
    merged_skill = f"pdf_docx_fused_{ts}"
    source_hashes = {}
    for sid in source_skills:
        raw_dir = SKILL_REPO / "raw" / sid
        raw_dir.mkdir(parents=True, exist_ok=True)
        md_path = raw_dir / "1.0.0.md"
        md_path.write_text(f"---\nskill_id: {sid}\nversion: 1.0.0\n---\n", encoding="utf-8")
        sha_path = raw_dir / "1.0.0.sha256"
        sha_path.write_text(sha256_file(md_path), encoding="utf-8")
        source_hashes[sid] = f"sha256:{sha_path.read_text(encoding='utf-8').strip()}"
        print(f"  {sid}: baseline_hash={source_hashes[sid][:32]}...")

    # ===== Step 2:task_create =====
    print("\n[Step 2] task_create 创建 Fusion 任务...")
    context = {
        "factory_kind": "fusion",
        "source_skills": source_skills,
        "skill_id": merged_skill,
        "weekly_run_count": 100,
        "weekly_fail_rate": 0.10,
        "consecutive_same_error": 2,
        "current_quota": {"weekly_iteration_quota": 3, "monthly_cross_skill_quota": 2},
        "archive_anomaly": None,
        "trigger_source": "scheduled",
        "author": "monitor_agent",
    }
    context_path = WORKSPACE / "drafts" / "fusion_smoke_context.json"
    context_path.parent.mkdir(parents=True, exist_ok=True)
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")

    rc, out, err = run_cmd([
        "python", "scripts/task_create.py",
        "--skill-id", merged_skill,
        "--context", str(context_path),
    ])
    if rc != 0:
        print(f"FAIL: task_create failed: {err}")
        return 1

    task_files = sorted(TASKS_DIR.glob("evolve-*.json"), key=lambda p: p.stat().st_mtime)
    task_id = task_files[-1].stem
    print(f"  任务 ID:{task_id}")

    # ===== Step 3:fusion_agent 起草 ChangePlan =====
    print("\n[Step 3] fusion_agent 起草 ChangePlan + manifest...")
    fused_dir = SKILL_REPO / "fused" / merged_skill / task_id
    fused_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = fused_dir / "manifest.md"
    manifest_content = f"""# Fusion Manifest

## 源 Skills
- {source_skills[0]} (hash: {source_hashes[source_skills[0]][:32]}...)
- {source_skills[1]} (hash: {source_hashes[source_skills[1]][:32]}...)

## 融合目标
{merged_skill}

## 子能力清单
- 抽取 PDF 文本
- 抽取 Word 文本
- 统一 API 路由

## 公共依赖
- pypdf>=3.0.0
- python-docx>=1.1.0

## 测试覆盖
- 单元测试:fusion_unit.py
- 集成测试:fusion_integration.py
"""
    manifest_path.write_text(manifest_content, encoding="utf-8")

    (fused_dir / "merged.md").write_text(f"# {merged_skill}\n", encoding="utf-8")
    (fused_dir / "metadata.json").write_text(json.dumps({
        "task_id": task_id,
        "factory_kind": "fusion",
        "merged_skill_id": merged_skill,
        "source_skills": source_skills,
        "common_dependencies": ["pypdf>=3.0.0", "python-docx>=1.1.0"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  manifest_path: {manifest_path}")

    change_plan_data = {
        "section": "evolvable_section",
        "modify_action": "cross_skill_absorb",
        "riskSuggestion": "L3",
        "suggest_level": "L3",
        "is_cross_learn": True,
        "source_skill_id": source_skills[0],
        "patch_ref": {"path": f"drafts/{task_id}.patch", "hash": "sha256:dummy"},
        "factory_metadata": {
            "kind": "fusion",
            "source_skills": source_skills,
            "merged_skill_id": merged_skill,
            "common_dependencies": ["pypdf>=3.0.0", "python-docx>=1.1.0"],
            "manifest_path": str(manifest_path),
            "context_isolation_design": {
                "shared_namespace": f"{merged_skill}.shared",
                "isolated_namespaces": {
                    source_skills[0]: f"{merged_skill}.{source_skills[0]}",
                    source_skills[1]: f"{merged_skill}.{source_skills[1]}",
                },
            },
            "created_by": "fusion_agent",
            "created_at": now_iso(),
        },
        "author": "fusion_agent",
    }
    change_plan_path = WORKSPACE / "drafts" / f"{task_id}_change_plan.json"
    change_plan_path.write_text(json.dumps(change_plan_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # ===== Step 4:task_update state machine =====
    print("\n[Step 4] task_update pending→analyzing→planned operator=fusion_agent...")
    for new_status, label in [("analyzing", "Refine agent 进入 analyzing"), ("planned", "Refine agent 完成")]:
        rc, out, err = run_cmd([
            "python", "scripts/task_update.py", "update",
            task_id, "change_plan", new_status, "fusion_agent",
            "--data", str(change_plan_path),
            "--note", label,
        ])
        if rc != 0:
            print(f"FAIL: task_update→{new_status}: {err}")
            return 1
        print(f"  {out.strip()}")

    # ===== Step 5:校验 Fusion metadata =====
    print("\n[Step 5] 校验 Fusion metadata(check_fusion_metadata.py)...")
    rc, out, err = run_cmd(["python", "scripts/check_fusion_metadata.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_fusion_metadata: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 6:judge §8 + executor =====
    print("\n[Step 6] judge §8 + executor 落地...")
    judge_data = {
        "version": "1.1.0", "task_id": task_id, "timestamp": now_iso(),
        "skill_id": merged_skill, "section": "evolvable_section", "level": "L3",
        "action": {"type": "cross_skill_absorb", "source_skills": source_skills},
        "patch_ref": {"path": str(manifest_path), "hash": "sha256:dummy"},
        "verification": {"rule": "l3_admission", "passed": True},
        "judge_ref": "judge_agent_v1", "status": "approved", "reject_reason": None,
        "evaluation_report": {
            "acceptance_passed": True, "factory_kind": "fusion",
            "checked_rules": ["source_skills_len>=2", "manifest_exists", "manifest_complete", "common_deps_union"],
            "metrics": {"exec_time_ms": 1024, "token_cost": 8500, "memory_mb": 128, "error_rate": 0.05},
            "judge_signoff": "approved", "timestamp": now_iso(),
        },
    }
    judge_path = WORKSPACE / "drafts" / f"{task_id}_judge.json"
    judge_path.write_text(json.dumps(judge_data, ensure_ascii=False, indent=2), encoding="utf-8")

    for new_status, label in [("judging", "§8 进行中"), ("executing", "§8 通过")]:
        rc, _, _ = run_cmd([
            "python", "scripts/task_update.py", "update",
            task_id, "judge_result", new_status, "judge_agent",
            "--data", str(judge_path), "--note", label,
        ])
        if rc != 0:
            print(f"FAIL: judge→{new_status}")
            return 1

    execute_data = {
        "status": "success", "git_commit_id": "fusion1234",
        "before_hash": "sha256:old", "after_hash": "sha256:new",
        "core_body_touched": False, "wakeup_kind": "none",
        "trace_id": task_id, "author": "execute_agent",
    }
    execute_path = WORKSPACE / "drafts" / f"{task_id}_execute.json"
    execute_path.write_text(json.dumps(execute_data, ensure_ascii=False, indent=2), encoding="utf-8")
    rc, _, _ = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "execute_result", "finished", "execute_agent",
        "--data", str(execute_path), "--note", "L3 fusion 落地",
    ])
    if rc != 0:
        print(f"FAIL: execute_result")
        return 1

    # ===== Step 7:evolution_log =====
    print("\n[Step 7] evolution_log 写入...")
    EVOLUTION_LOG.mkdir(parents=True, exist_ok=True)
    with (EVOLUTION_LOG / f"{datetime.now().strftime('%Y-%m-%d')}.fault.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": now_iso(), "task_id": task_id, "factory_kind": "fusion",
            "skill_id": merged_skill, "level": "L3", "actor": "execute_agent",
            "event": "fusion_finished",
            "track": "fault",
        }, ensure_ascii=False) + "\n")

    # ===== Step 8:归档 =====
    print("\n[Step 8] task_archive 归档...")
    rc, out, err = run_cmd(["python", "scripts/task_archive.py", task_id])
    if rc != 0:
        print(f"FAIL: task_archive: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== 校验 =====
    print("\n" + "=" * 60)
    archive_file = WORKSPACE / "tasks" / "archive" / f"{task_id}.json"
    assert archive_file.exists(), f"归档文件缺失:{archive_file}"

    archived = json.loads(archive_file.read_text(encoding="utf-8"))
    assert archived["task_status"] == "archived"
    assert archived["change_plan"]["factory_metadata"]["kind"] == "fusion"
    assert archived["change_plan"]["is_cross_learn"] is True
    assert len(archived["change_plan"]["factory_metadata"]["source_skills"]) >= 2

    assert manifest_path.exists(), "manifest.md 缺失"
    assert (fused_dir / "metadata.json").exists(), "metadata.json 缺失"

    print(f"\n✓ Fusion e2e 通过:")
    print(f"  - task_id: {task_id}")
    print(f"  - merged_skill: {merged_skill}")
    print(f"  - source_skills: {source_skills}")
    print(f"  - fused/ 产物: {fused_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())