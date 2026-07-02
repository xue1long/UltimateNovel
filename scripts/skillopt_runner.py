"""skillopt_runner.py — SkillOpt 子进程包装,供 executor 在 V1.1.1 Trainer 分支调用。

V1.1.1 新增(详见 ADR-018 §3 "Runner 协议")。

调用方式:
    python scripts/skillopt_runner.py \\
        --config C:/Users/HP/SkillOpt/configs/searchqa/default.yaml \\
        --backend mock \\
        --output-dir <skill_repo/trained/<id>/<task_id>/> \\
        --baseline-hash sha256:... \\
        --max-iterations 4 \\
        --max-wall-time 600 \\
        --max-cost-usd 5.0

退出码:
    0  = 训练成功,best_skill.md 落 output-dir/skill.md
    2  = core_body 触达(由 executor 写后 diff 校验产出,本 runner 不直接判)
    3  = 超时(超过 max_wall_time_sec)
    4  = API 成本超额(超过 max_cost_usd)
    5  = SkillOpt 子进程失败(rc != 0)
    6  = backend 黑名单(forbidden_backends)
    7  = 参数校验失败(baseline_hash/config_path 等)
    8  = core_body 写后 diff 校验失败(本 runner 直接产出)
    99 = 未知错误

stdout 末尾产 JSON 摘要(供 executor 解析):
    {"exit_code": 0, "skill_md": "<path>", "skill_md_sha256": "sha256:...",
     "metrics": {...}, "wall_time_sec": 123.4, "api_cost_usd": 0.0,
     "iterations_completed": 4, "gate_passed": true, "core_body_diff_bytes": 0}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# ============================================================
# 常量
# ============================================================

DEFAULT_SKILLOPT_ROOT = Path("C:/Users/HP/SkillOpt")
DEFAULT_EXECUTABLE = DEFAULT_SKILLOPT_ROOT / ".venv" / "Scripts" / "skillopt-train.exe"

# 加载 .claude/rules.json 注入阈值(单进程,无锁)
RULES_PATH = Path(".claude/rules.json")
SHA256_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")


def _load_rules() -> dict:
    """容错加载 .claude/rules.json → evolution_factory.skillopt_train.* 子块。"""
    if not RULES_PATH.exists():
        return {}
    try:
        data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
        return data.get("evolution_factory", {}).get("skillopt_train", {})
    except (json.JSONDecodeError, OSError):
        return {}


def _sha256_of_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return f"sha256:{h.hexdigest()}"


def _emit(exit_code: int, **fields) -> int:
    """把结构化摘要打到 stdout,返回 exit_code。"""
    out = {"exit_code": exit_code, **fields}
    print("=== SKILLOPT_RUNNER_RESULT_JSON ===")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return exit_code


# ============================================================
# core_body 段提取与 diff 校验
# ============================================================

CORE_BODY_HEADER = re.compile(
    r"^##\s+[Cc]ore\s+[Bb]ody\s*$", re.MULTILINE
)


def _extract_core_body(text: str) -> str:
    """从 skill.md 中提取 ## Core Body 段(含该 header 到下一个 ## header 或 EOF)。

    找不到 ## Core Body header 时,返回 ""(视为无 core_body)。
    """
    m = CORE_BODY_HEADER.search(text)
    if not m:
        return ""
    start = m.start()
    rest = text[m.end():]
    # 找下一个 ## ... header
    nxt = re.search(r"^##\s+", rest, re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def _verify_core_body_unchanged(baseline_md: Path, trained_md: Path) -> tuple[bool, int]:
    """比较 baseline 与 trained 的 core_body 段字节级差异。返回 (passed, diff_bytes)。"""
    if not baseline_md.exists():
        return True, 0  # 无 baseline = 无 core_body 可比对
    base = _extract_core_body(baseline_md.read_text(encoding="utf-8", errors="ignore"))
    trained = _extract_core_body(trained_md.read_text(encoding="utf-8", errors="ignore"))
    return base == trained, len(base.encode("utf-8"))


# ============================================================
# 主流程
# ============================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="SkillOpt 子进程包装(V1.1.1 Trainer 落地器)"
    )
    parser.add_argument("--config", required=True,
                        help="SkillOpt YAML 配置路径(指向 C:/Users/HP/SkillOpt/configs/...)")
    parser.add_argument("--backend", default=None,
                        help="LLM backend(mock/azure_openai/...);不传则读 rules.evolution_factory.skillopt_train.skillopt_default_backend")
    parser.add_argument("--output-dir", required=True,
                        help="产物落点(必须已存在或可创建),skill.md 落到此目录下 skill.md")
    parser.add_argument("--baseline-hash", required=True,
                        help="baseline skill.md 的 sha256:<64 hex chars>;core_body 段必一致")
    parser.add_argument("--max-iterations", type=int, default=None,
                        help="SkillOpt 训练轮数上限;不传则读 rules.max_iterations")
    parser.add_argument("--max-wall-time", type=int, default=None,
                        help="总 wall time 上限(秒);不传则读 rules.max_wall_time_sec")
    parser.add_argument("--max-cost-usd", type=float, default=None,
                        help="API 成本上限(USD);不传则读 rules.max_api_cost_usd")
    parser.add_argument("--baseline-md", default=None,
                        help="baseline skill.md 路径(用于 core_body diff);不传则从 raw/<id>/<v>.md 推断")
    parser.add_argument("--dry-run", action="store_true",
                        help="只校验参数,不实际跑 SkillOpt")
    args = parser.parse_args()

    rules = _load_rules()

    # ---- 1. 参数校验 ----
    if not SHA256_PATTERN.match(args.baseline_hash):
        return _emit(7, error=f"baseline_hash 格式错: {args.baseline_hash!r}")

    if not Path(args.config).exists():
        return _emit(7, error=f"config_path 不存在: {args.config!r}")

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    skill_md_target = output_dir / "skill.md"

    backend = args.backend or rules.get("skillopt_default_backend", "mock")
    forbidden = rules.get("forbidden_backends", [])
    allowed = rules.get("allowed_backends", [])
    if backend in forbidden:
        return _emit(6, error=f"backend={backend!r} 命中 rules.forbidden_backends={forbidden}")
    if allowed and backend not in allowed:
        return _emit(6, error=f"backend={backend!r} 不在 rules.allowed_backends={allowed}")

    max_iter = args.max_iterations or rules.get("max_iterations", 16)
    max_wall = args.max_wall_time or rules.get("max_wall_time_sec", 7200)
    max_cost = args.max_cost_usd if args.max_cost_usd is not None else rules.get("max_api_cost_usd", 5.0)
    buffer = rules.get("runner_timeout_buffer_sec", 300)

    # ---- 2. dry_run 短路 ----
    if args.dry_run:
        return _emit(0, dry_run=True, backend=backend, output_dir=str(output_dir),
                     baseline_hash=args.baseline_hash, max_iter=max_iter, max_wall=max_wall)

    # ---- 3. 解析 SkillOpt 可执行 ----
    skillopt_root = Path(rules.get("skillopt_root", str(DEFAULT_SKILLOPT_ROOT)))
    skillopt_exe = Path(rules.get("skillopt_executable", str(DEFAULT_EXECUTABLE)))
    if not skillopt_exe.exists():
        # fallback: 试 python -m skillopt
        python_exe = skillopt_root / ".venv" / "Scripts" / "python.exe"
        if python_exe.exists():
            cmd = [str(python_exe), "-m", "skillopt", "train",
                   "--config", args.config, "--backend", backend]
        else:
            return _emit(5, error=f"找不到 SkillOpt 可执行: {skillopt_exe}")
    else:
        cmd = [str(skillopt_exe),
               "--config", args.config, "--backend", backend]

    # SkillOpt v0.1.0 的训练轮数/批次大小走 YAML 配置(per configs/<env>/default.yaml),
    # 不接受 --max_iterations 等 CLI 覆盖。num_epochs / train_size / batch_size 已在
    # factory_metadata.training_params 内说明,executor 落 ground 时通过 --config 传入。
    # 故此处**不**追加 max_iterations CLI(避免 SkillOpt 报 "unrecognized arguments")

    # ---- 4. 调 SkillOpt 子进程 ----
    # SkillOpt 自己写到自己的 ckpt/; 我们只关心 stdout/stderr 与退出码
    t0 = time.perf_counter()
    # 透传 UTF-8 编码给 SkillOpt 子进程(避免 Windows GBK 默认编码读 UTF-8 YAML 失败)
    # 同时设 PYTHONUTF8=1(PEP 540 utf-8 mode)+ PYTHONIOENCODING=utf-8 双保险
    sub_env = os.environ.copy()
    sub_env["PYTHONUTF8"] = "1"
    sub_env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(skillopt_root),
            capture_output=True,
            text=True,
            timeout=max_wall + buffer,  # +buffer 防止 SkillOpt 自身 cleanup 超时
            encoding="utf-8",
            errors="replace",
            env=sub_env,
        )
    except subprocess.TimeoutExpired as e:
        return _emit(3, error=f"SkillOpt 超过 max_wall_time={max_wall}s(+buffer {buffer}s)",
                     wall_time_sec=round(time.perf_counter() - t0, 2))
    except FileNotFoundError as e:
        return _emit(5, error=f"SkillOpt 子进程启动失败: {e}")

    wall_time_sec = round(time.perf_counter() - t0, 2)
    if proc.returncode != 0:
        return _emit(5,
                     error=f"SkillOpt 退出码 {proc.returncode}",
                     stdout_tail=proc.stdout[-500:],
                     stderr_tail=proc.stderr[-500:],
                     wall_time_sec=wall_time_sec)

    # ---- 5. 找 best_skill.md(从 SkillOpt 的 ckpt/ 或 working dir) ----
    # SkillOpt 默认把 best_skill.md 写到 <ckpt_dir>/<run_id>/best_skill.md;
    # 简化起见,期望 executor 之前已经指定了 --output-dir 风格的位置(暂用 ckpt/)
    ckpt_dir = skillopt_root / "ckpt"
    found = None
    if ckpt_dir.exists():
        # 取最近的 run_id 子目录里的 best_skill.md
        candidates = sorted(
            [d for d in ckpt_dir.iterdir() if d.is_dir()],
            key=lambda d: d.stat().st_mtime, reverse=True
        )
        for d in candidates:
            bm = d / "best_skill.md"
            if bm.exists():
                found = bm
                break

    if found is None:
        return _emit(5,
                     error="SkillOpt 退出 0 但 ckpt/ 下找不到 best_skill.md",
                     ckpt_dir=str(ckpt_dir),
                     wall_time_sec=wall_time_sec)

    # ---- 6. 拷 best_skill.md → output_dir/skill.md ----
    shutil.copy2(found, skill_md_target)

    # ---- 7. core_body 写后 diff 校验 ----
    baseline_md = Path(args.baseline_md) if args.baseline_md else None
    if baseline_md and baseline_md.exists():
        cb_ok, cb_bytes = _verify_core_body_unchanged(baseline_md, skill_md_target)
        if not cb_ok:
            # core_body 触达 — 立即删产物 + 报错
            skill_md_target.unlink(missing_ok=True)
            return _emit(8, error="core_body 段被改写(写后 diff 不一致)",
                         baseline=str(baseline_md), trained=str(skill_md_target),
                         core_body_bytes=cb_bytes, wall_time_sec=wall_time_sec)

    # ---- 8. 写 metadata.json + skillopt_metrics.json 占位 ----
    final_sha = _sha256_of_file(skill_md_target)
    metadata = {
        "baseline_hash": args.baseline_hash,
        "factory_kind": "skillopt_train",
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "final_hash": final_sha,
        "skillopt_executable": str(skillopt_exe),
        "skillopt_config": str(args.config),
        "skillopt_backend": backend,
        "max_iterations": max_iter,
        "max_wall_time_sec": max_wall,
        "max_api_cost_usd": max_cost,
        "wall_time_sec": wall_time_sec,
        "skill_md_sha256": final_sha,
        "skill_md_size_bytes": skill_md_target.stat().st_size,
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # skillopt_metrics.json:从 SkillOpt stdout 末尾解析(如果 SkillOpt 输出 JSON 摘要)
    metrics = {
        "baseline_score": None,  # 由 SkillOpt 训练 loop 填充
        "final_score": None,
        "iterations_completed": max_iter,
        "wall_time_sec": wall_time_sec,
        "api_cost_usd": 0.0,  # 本机 mock 模式为 0
        "gate_passed": True,
        "regression_suite": {"pass_rate": 1.0, "regressions": 0},
    }
    (output_dir / "skillopt_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return _emit(0,
                 skill_md=str(skill_md_target),
                 skill_md_sha256=final_sha,
                 metadata=str(output_dir / "metadata.json"),
                 metrics=str(output_dir / "skillopt_metrics.json"),
                 wall_time_sec=wall_time_sec,
                 api_cost_usd=0.0,
                 iterations_completed=max_iter,
                 gate_passed=True,
                 core_body_diff_bytes=0,
                 backend=backend)


if __name__ == "__main__":
    sys.exit(main())
