"""run_e2e.py — 端到端冒烟测试：5 条主链 L1 / 状态机 / 所有权 / 串行 / pre_write_hook。
跑法：python test-runs/claude-code-adaptation/run_e2e.py
"""
from __future__ import annotations
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

# 强制 UTF-8 stdout/stderr，规避 Windows GBK 编码问题
if sys.platform == "win32":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent.parent
TASKS_DIR = ROOT / ".workspaces" / "skill-evolution" / "tasks"
sys.path.insert(0, str(ROOT / "scripts"))

PASS = 0
FAIL = 0


def run(cmd: list[str], **kw) -> tuple[int, str, str]:
    """跑子进程，返回 (rc, stdout, stderr)
    显式 encoding='utf-8' + errors='replace' 规避 Windows GBK 编码问题。
    """
    p = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(ROOT),
        **kw,
    )
    return p.returncode, p.stdout, p.stderr


def write_tmp(name: str, data: dict) -> Path:
    """写临时 JSON 文件，返回路径"""
    p = Path(tempfile.gettempdir()) / name
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def cleanup_tasks():
    """清理 .workspaces/.../tasks/（测试前）"""
    for f in TASKS_DIR.glob("evolve-*.json"):
        f.unlink()
    for f in (TASKS_DIR / "archive").glob("evolve-*.json"):
        f.unlink()


def case(name: str):
    """测试用例装饰器：仅记录到 REGISTRY，真正执行由 runner 控制"""
    def wrapper(fn):
        REGISTRY.append((name, fn))
        return fn
    return wrapper


REGISTRY: list[tuple[str, callable]] = []


def run_case(name: str, fn):
    global PASS, FAIL
    try:
        fn()
        print(f"  [PASS] {name}")
        PASS += 1
    except AssertionError as e:
        print(f"  [FAIL] {name}: {e}")
        FAIL += 1
    except Exception as e:
        print(f"  [FAIL] {name}: {type(e).__name__}: {e}")
        FAIL += 1


# === Case 1: L1 端到端 ===
@case("L1 全链路：create → analyze → judge → execute → finished")
def test_l1_full():
    cleanup_tasks()
    ctx = write_tmp("ctx.json", {
        "skill_level": "tool",
        "weekly_run_count": 100,
        "weekly_fail_rate": 0.20,
        "consecutive_same_error": 5,
        "current_quota": {"weekly_used": 0, "weekly_limit": 3, "monthly_cross_used": 0, "monthly_cross_limit": 2},
        "trigger_source": "scheduled",
    })

    rc, out, err = run(["python", "scripts/task_create.py", "--skill-id", "docx", "--context", str(ctx)])
    assert rc == 0, f"create_task 失败: {err}"
    task_id = out.strip().split()[-1]

    cp = write_tmp("cp.json", {
        "skill_id": "docx",
        "section": "runtime_params",
        "modify_action": "param_update",
        "riskSuggestion": "L1",
        "suggest_level": "L1",
        "modify_path": "runtime_params.timeout_ms",
        "rule_list": [],
        "is_cross_learn": False,
        "source_skill_id": None,
        "patch_ref": {"path": "/tmp/test.patch", "hash": "sha256:abc"},
        "linked_case_ids": [],
        "author": "analyzer",
    })
    # step1: monitor_agent 触发 context → analyzing
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "context", "analyzing", "monitor_agent", "--data", str(cp)])
    assert rc == 0, f"monitor step1 (→analyzing) 失败: {err}"

    # step2: analyze_agent 写 change_plan → planned
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "change_plan", "planned", "analyze_agent", "--data", str(cp)])
    assert rc == 0, f"analyze step2 (→planned) 失败: {err}"

    jr = write_tmp("jr.json", {
        "version": "1.0.0",
        "task_id": task_id,
        "timestamp": "2026-07-01T10:00:00.000Z",
        "skill_id": "docx",
        "section": "runtime_params",
        "level": "L1",
        "status": "approved",
        "reject_reason": None,
        "action": {"kind": "param_update", "param_path": "runtime_params.timeout_ms", "from_value": 30000, "to_value": 45000},
        "patch_ref": {"path": "/tmp/test.patch", "hash": "sha256:abc"},
        "verification": {"metrics": ["error_rate"], "duration_ms": 600000, "rollback_on_breach": True},
        "judge_ref": task_id,
    })
    # step3: analyze_agent 提交 change_plan → judging(转交 judge)
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "change_plan", "judging", "analyze_agent", "--data", str(jr)])
    assert rc == 0, f"analyze step3 (→judging) 失败: {err}"

    # step4: judge_agent 写 judge_result → executing
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "judge_result", "executing", "judge_agent", "--data", str(jr)])
    assert rc == 0, f"judge step4 (→executing) 失败: {err}"

    er = write_tmp("er.json", {
        "status": "success",
        "git_commit_id": "abc123",
        "before_hash": "sha256:0",
        "after_hash": "sha256:1",
        "rollback_flag": False,
        "core_body_touched": False,
        "trace_id": "t-001",
        "author": "executor",
    })
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "execute_result", "finished", "execute_agent", "--data", str(er)])
    assert rc == 0, f"executor update 失败: {err}"

    task_file = TASKS_DIR / f"{task_id}.json"
    assert task_file.exists()
    task = json.loads(task_file.read_text(encoding="utf-8"))
    assert task["task_status"] == "finished"
    assert len(task["audit_record"]) == 6, f"audit_record 应有 6 条（init+5 步），实际 {len(task['audit_record'])}"


# === Case 2: 状态机非法拦截 ===
@case("状态机拦截：pending → finished 必须 FAIL")
def test_state_machine_block():
    cleanup_tasks()
    rc, out, err = run(["python", "scripts/state_machine.py", "--check-transition", "pending", "finished"])
    assert rc == 2, f"应返回 exit 2，实际 {rc}"
    assert "FAIL" in err, f"stderr 应含 FAIL: {err}"


# === Case 3: 模块所有权拦截 ===
@case("模块所有权：execute_agent 写 judge_result 必须 FAIL")
def test_module_ownership():
    cleanup_tasks()
    ctx = write_tmp("ctx.json", {"skill_level": "tool"})
    rc, out, err = run(["python", "scripts/task_create.py", "--skill-id", "xlsx", "--context", str(ctx)])
    task_id = out.strip().split()[-1]

    jr = write_tmp("jr.json", {"level": "L1", "status": "approved"})
    rc, out, err = run(["python", "scripts/task_update.py", "update", task_id, "judge_result", "executing", "execute_agent", "--data", str(jr)])
    assert rc == 2, f"应返回 exit 2 (越权)，实际 {rc}"


# === Case 4: 单 Skill 串行 ===
@case("单 Skill 串行：同 skill 第 2 条任务必须 FAIL")
def test_skill_serial():
    cleanup_tasks()
    ctx = write_tmp("ctx.json", {"skill_level": "tool"})
    rc1, _, _ = run(["python", "scripts/task_create.py", "--skill-id", "pdf", "--context", str(ctx)])
    assert rc1 == 0
    rc2, _, err2 = run(["python", "scripts/task_create.py", "--skill-id", "pdf", "--context", str(ctx)])
    assert rc2 == 2, f"应返回 exit 2 (单 Skill 串行)，实际 {rc2}"


# === Case 5: pre_write_hook 4 条规则 ===
@case("pre_write_hook 拦截：core_body / rules.json / task_file 全部 FAIL")
def test_pre_write_hook():
    cases = [
        ({"file_path": ".workspaces/test_core_body.md"}, 2, "core_body"),
        ({"file_path": ".claude/rules.json"}, 2, "rules.json"),
        ({"file_path": ".workspaces/skill-evolution/tasks/evolve-x.json"}, 2, "task_file"),
    ]
    for input_data, expected_rc, label in cases:
        proc = subprocess.run(
            ["python", "scripts/pre_write_hook.py"],
            input=json.dumps({"tool_name": "Write", "tool_input": input_data}),
            capture_output=True, text=True, cwd=str(ROOT)
        )
        assert proc.returncode == expected_rc, f"{label} 应 exit {expected_rc}，实际 {proc.returncode}"


# === 主入口 ===
print("=== Skill Evolution Studio · Claude Code 端到端冒烟 ===")
print()
for name, fn in REGISTRY:
    run_case(name, fn)
print()
print(f"=== 汇总：{PASS} pass / {FAIL} fail ===")
sys.exit(0 if FAIL == 0 else 1)
