"""Workflow 任务端到端冒烟测试(V1.1 新增)。

模拟:
  1. 用户输入 workflow_request(搭一条:接 docx → 抽表 → LLM 总结 → 翻译 → 重新生成 docx)
  2. orchestrator 调 task_create.py 创 evolve-* 任务(factory_kind=workflow)
  3. workflow_builder_agent 编排 definition.json + bindings.json + versions.json
  4. task_update.py stage=change_plan operator=workflow_builder_agent
  5. judge §8 acceptance_verify(节点 ID 唯一 + DAG + bindings 非空)
  6. executor 落地 workflow_config/products/<wf_id>.json
  7. evolution_log 写入
  8. task_archive 归档

通过标准:
  - workflow_config/<wf_id>/definition.json 合法(JSON Schema)
  - check_workflow_json.py PASS
  - workflow_ref.path + workflow_ref.hash 完整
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
WORKFLOW_CONFIG = WORKSPACE / "workflow_config"
EVOLUTION_LOG = WORKSPACE / "evolution_log"


def run_cmd(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    return proc.returncode, proc.stdout, proc.stderr


def now_iso():
    return datetime.now().isoformat()


def sha256_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def main() -> int:
    print("=" * 60)
    print("Workflow 任务 e2e 冒烟测试(V1.1)")
    print("=" * 60)

    ts = int(time.time())
    workflow_id = f"document-translation-pipeline-smoke-{ts}"

    # ===== Step 1:task_create =====
    print("\n[Step 1] task_create 创建 Workflow 任务...")
    context = {
        "factory_kind": "workflow",
        "skill_id": workflow_id,
        "workflow_spec": {
            "nodes": [
                {"id": "ingest_docx", "type": "skill"},
                {"id": "extract_table", "type": "skill"},
                {"id": "summarize", "type": "loop"},
                {"id": "translate", "type": "skill"},
                {"id": "generate_docx", "type": "skill"},
            ],
            "edges": [
                {"from": "ingest_docx", "to": "extract_table"},
                {"from": "extract_table", "to": "summarize"},
                {"from": "summarize", "to": "translate"},
                {"from": "translate", "to": "generate_docx"},
            ],
        },
        "weekly_run_count": 100,
        "weekly_fail_rate": 0.10,
        "consecutive_same_error": 2,
        "current_quota": {"weekly_iteration_quota": 3, "monthly_cross_skill_quota": 2},
        "archive_anomaly": None,
        "trigger_source": "scheduled",
        "author": "monitor_agent",
    }
    context_path = WORKSPACE / "drafts" / "workflow_smoke_context.json"
    context_path.parent.mkdir(parents=True, exist_ok=True)
    context_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")

    rc, out, err = run_cmd([
        "python", "scripts/task_create.py",
        "--skill-id", workflow_id,
        "--context", str(context_path),
    ])
    if rc != 0:
        print(f"FAIL: task_create: {err}")
        return 1

    task_files = sorted(TASKS_DIR.glob("evolve-*.json"), key=lambda p: p.stat().st_mtime)
    task_id = task_files[-1].stem
    print(f"  任务 ID:{task_id}")

    # ===== Step 2:workflow_builder 生成 definition.json + bindings.json + versions.json =====
    print("\n[Step 2] workflow_builder_agent 生成 workflow_config/<wf_id>/...")
    wf_dir = WORKFLOW_CONFIG / workflow_id
    wf_dir.mkdir(parents=True, exist_ok=True)

    definition = {
        "workflow_id": workflow_id,
        "version": "1.0.0",
        "nodes": [
            {"id": "ingest_docx", "type": "skill", "skill_ref": "docx@1.4.2",
             "input_mapping": {"file_path": "${input.file_path}"},
             "output_mapping": {"text": "${node.output.text}"},
             "on_error": "retry"},
            {"id": "extract_table", "type": "skill", "skill_ref": "table-extract@2.0.0",
             "input_mapping": {"text": "${nodes.ingest_docx.output.text}"},
             "output_mapping": {"tables": "${node.output.tables}"},
             "on_error": "fallback"},
            {"id": "summarize", "type": "loop", "loop_body": ["summarize_one"],
             "loop_until": "${node.output.iteration >= 10}", "max_iterations": 10,
             "on_error": "abort"},
            {"id": "translate", "type": "skill", "skill_ref": "translate@1.0.0",
             "input_mapping": {"text": "${nodes.summarize.output.text}"},
             "output_mapping": {"translated_text": "${node.output.text}"},
             "on_error": "skip"},
            {"id": "generate_docx", "type": "skill", "skill_ref": "docx-generate@1.0.0",
             "input_mapping": {"text": "${nodes.translate.output.translated_text}"},
             "output_mapping": {"file_path": "${node.output.file_path}"},
             "on_error": "abort"},
        ],
        "edges": [
            {"from": "ingest_docx", "to": "extract_table"},
            {"from": "extract_table", "to": "summarize"},
            {"from": "summarize", "to": "translate"},
            {"from": "translate", "to": "generate_docx"},
        ],
        "branches": [],
        "error_handlers": {
            "ingest_docx": {"on_error": "retry", "max_retries": 3, "timeout_ms": 5000},
            "extract_table": {"on_error": "fallback", "fallback_node": "skip"},
            "summarize": {"on_error": "abort"},
            "translate": {"on_error": "skip"},
            "generate_docx": {"on_error": "abort"},
        },
        "config": {
            "max_execution_time_ms": 30000,
            "parallelism_limit": 3,
        },
    }
    definition_path = wf_dir / "definition.json"
    definition_path.write_text(json.dumps(definition, ensure_ascii=False, indent=2), encoding="utf-8")
    definition_hash = f"sha256:{sha256_str(definition_path.read_text(encoding='utf-8'))}"
    print(f"  definition.json 写入({len(definition['nodes'])} 节点,{len(definition['edges'])} 边)")

    bindings = {
        "workflow_id": workflow_id,
        "bindings": {
            "ingest_docx": {"skill_id": "docx", "skill_version": "1.4.2", "frozen": False},
            "extract_table": {"skill_id": "table-extract", "skill_version": "2.0.0", "frozen": False},
            "summarize": {"skill_id": "llm-summarize", "skill_version": "1.0.0", "frozen": False},
            "translate": {"skill_id": "translate", "skill_version": "1.0.0", "frozen": False},
            "generate_docx": {"skill_id": "docx-generate", "skill_version": "1.0.0", "frozen": False},
        },
        "frozen": False,
    }
    (wf_dir / "bindings.json").write_text(json.dumps(bindings, ensure_ascii=False, indent=2), encoding="utf-8")

    versions = {
        "workflow_id": workflow_id,
        "versions": [
            {"version": "1.0.0", "created_at": now_iso(), "created_by": "workflow_builder_agent",
             "summary": "初始版本,5 节点串行+loop"},
        ],
    }
    (wf_dir / "versions.json").write_text(json.dumps(versions, ensure_ascii=False, indent=2), encoding="utf-8")

    # ===== Step 3:task_update state machine =====
    print("\n[Step 3] task_update pending→analyzing→planned operator=workflow_builder_agent...")
    change_plan_data = {
        "section": "evolvable_section",
        "modify_action": "rule_append",
        "riskSuggestion": "L2",
        "suggest_level": "L2",
        "is_cross_learn": False,
        "patch_ref": {"path": str(definition_path), "hash": definition_hash},
        "workflow_ref": {"path": str(definition_path), "hash": definition_hash},
        "factory_metadata": {
            "kind": "workflow",
            "workflow_id": workflow_id,
            "version": "1.0.0",
            "node_count": len(definition["nodes"]),
            "edge_count": len(definition["edges"]),
            "is_dag": True,
            "created_by": "workflow_builder_agent",
            "created_at": now_iso(),
        },
        "author": "workflow_builder_agent",
    }
    change_plan_path = WORKSPACE / "drafts" / f"{task_id}_change_plan.json"
    change_plan_path.write_text(json.dumps(change_plan_data, ensure_ascii=False, indent=2), encoding="utf-8")

    for new_status, label in [("analyzing", "Workflow Builder analyzing"), ("planned", "Workflow Builder planned")]:
        rc, out, err = run_cmd([
            "python", "scripts/task_update.py", "update",
            task_id, "change_plan", new_status, "workflow_builder_agent",
            "--data", str(change_plan_path),
            "--note", label,
        ])
        if rc != 0:
            print(f"FAIL: task_update→{new_status}: {err}")
            return 1
        print(f"  {out.strip()}")

    # ===== Step 4:校验 Workflow JSON =====
    print("\n[Step 4] 校验 Workflow JSON(check_workflow_json.py)...")
    rc, out, err = run_cmd(["python", "scripts/check_workflow_json.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_workflow_json: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 5:judge §8 + executor =====
    print("\n[Step 5] judge §8 + executor 落地...")
    judge_data = {
        "version": "1.1.0", "task_id": task_id, "timestamp": now_iso(),
        "skill_id": workflow_id, "section": "evolvable_section", "level": "L2",
        "action": {"type": "rule_append", "rule": "workflow_built"},
        "patch_ref": {"path": str(definition_path), "hash": definition_hash},
        "verification": {"rule": "level_judgment", "passed": True},
        "judge_ref": "judge_agent_v1", "status": "approved", "reject_reason": None,
        "evaluation_report": {
            "acceptance_passed": True, "factory_kind": "workflow",
            "checked_rules": ["node_ids_unique", "edges_no_dangling", "is_dag", "bindings_complete",
                               "workflow_ref_path_valid", "workflow_ref_hash_sha256"],
            "metrics": {"exec_time_ms": 156, "token_cost": 850, "memory_mb": 32, "error_rate": 0.01},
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
        "status": "success", "git_commit_id": "wf1234",
        "before_hash": "sha256:none", "after_hash": definition_hash,
        "core_body_touched": False, "wakeup_kind": "none",
        "trace_id": task_id, "author": "execute_agent",
        "workflow_ref": {"path": str(definition_path), "hash": definition_hash},
    }
    execute_path = WORKSPACE / "drafts" / f"{task_id}_execute.json"
    execute_path.write_text(json.dumps(execute_data, ensure_ascii=False, indent=2), encoding="utf-8")
    rc, _, _ = run_cmd([
        "python", "scripts/task_update.py", "update",
        task_id, "execute_result", "finished", "execute_agent",
        "--data", str(execute_path), "--note", "Workflow 落地",
    ])
    if rc != 0:
        print(f"FAIL: execute_result")
        return 1

    # ===== Step 6:evolution_log =====
    print("\n[Step 6] evolution_log 写入...")
    EVOLUTION_LOG.mkdir(parents=True, exist_ok=True)
    with (EVOLUTION_LOG / f"{datetime.now().strftime('%Y-%m-%d')}.fault.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": now_iso(), "task_id": task_id, "factory_kind": "workflow",
            "skill_id": workflow_id, "level": "L2", "actor": "execute_agent",
            "event": "workflow_built",
            "track": "fault",
        }, ensure_ascii=False) + "\n")

    # ===== Step 7:归档 =====
    print("\n[Step 7] task_archive 归档...")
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
    assert archived["change_plan"]["workflow_ref"]["path"] == str(definition_path)
    assert archived["change_plan"]["workflow_ref"]["hash"].startswith("sha256:")

    assert definition_path.exists(), "definition.json 缺失"
    assert (wf_dir / "bindings.json").exists()
    assert (wf_dir / "versions.json").exists()

    print(f"\n✓ Workflow e2e 通过:")
    print(f"  - task_id: {task_id}")
    print(f"  - workflow_id: {workflow_id}")
    print(f"  - workflow_config: {wf_dir}")
    print(f"  - definition_hash: {definition_hash[:32]}...")
    return 0


if __name__ == "__main__":
    sys.exit(main())