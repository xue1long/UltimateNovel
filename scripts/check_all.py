"""check_all.py — 串跑 runner：依次执行 7 个 checker 并汇总结果。"""

from __future__ import annotations

import argparse
import importlib
import sys
import time
from pathlib import Path

CHECKER_MODULES = (
    # V1.0 7 个核心
    "check_conventions",
    "check_agents_consistency",
    "check_state_machine_legality",
    "check_change_plan",
    "check_judge_result",
    "check_audit_record",
    "check_rules_json",
    # V1.1 新增 8 个(ADR-009/010/011/012)
    "check_refine_metadata",
    "check_fusion_metadata",
    "check_workflow_json",
    "check_skill_repo_layout",
    "check_evolution_log",
    "check_factory_paths",
    "check_knowledge_base",
    "check_embedding_backend",
    # V1.1.1 新增 1 个(ADR-018 SkillOpt Trainer metadata)
    "check_skillopt_metadata",
    # V1.1.2 [superpowers 借鉴] 新增 4 个
    # (C1) execute_result 完成态必含 evidence 三件套
    "check_completion_evidence",
    # (C2) L3+ change_plan 必含 systematic_debugging 四阶段
    "check_analyzer_phases",
    # (C3) iterations metadata.json 必含 RED 阶段证据
    "check_red_phase",
    # (C4) 借鉴段落必含 [source: obra/superpowers@<skill>] attribution
    "check_borrow_attribution",
)

# 接受 --root 的子 checker；其余（schema 类读 stdin/--path、rules.json 读 $HOME）
# 走各自默认路径，与 runner 的 --root 无关。
ROOT_AWARE_CHECKERS = frozenset({
    "check_conventions",
    "check_agents_consistency",
    "check_state_machine_legality",
    # V1.1 新增 checker 也接受 --root
    "check_refine_metadata",
    "check_fusion_metadata",
    "check_workflow_json",
    "check_skill_repo_layout",
    "check_evolution_log",
    "check_factory_paths",
    "check_knowledge_base",
    "check_embedding_backend",
    # V1.1.1 新增
    "check_skillopt_metadata",
    # V1.1.2 新增 root-aware
    "check_red_phase",          # 扫 iterations/ 下所有 metadata.json
    "check_borrow_attribution", # 扫 .claude/agents/*.md + scripts/*.{py,md}
})

# schema 五件套：默认情况下由 runner 注入 --path 指向 __fixtures__/，避免子 checker
# 因 stdin 是 tty 而打印 ⊘ 跳过。fixture 路径相对 scripts/__fixtures__/；
# 解析时优先用 --root（用户显式指定项目根），否则回退到 runner 自身的 __file__。
_SCHEMA_FIXTURE_NAMES = {
    "check_change_plan": "change_plan.fixture.json",
    "check_judge_result": "judge_result.fixture.json",
    "check_audit_record": "audit_record.fixture.json",
    # V1.1.2 新增 schema 校验 fixture
    "check_completion_evidence": "execute_result.fixture.json",
    "check_analyzer_phases": "change_plan_phases.fixture.json",
}


def _resolve_schema_fixture(name: str, root: Path | None) -> Path | None:
    """为 schema checker 解析 fixture 绝对路径；找不到则返回 None（让子 checker 自己决定）。"""
    filename = _SCHEMA_FIXTURE_NAMES.get(name)
    if filename is None:
        return None
    base = root if root is not None else Path(__file__).resolve().parent.parent
    return (base / "scripts" / "__fixtures__" / filename).resolve()


def _import_checker(name):
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    return importlib.import_module(name)


def _run_one(name, verbose, root):
    try:
        mod = _import_checker(name)
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ {name}: 加载失败 — {exc}")
        return False, 0.0

    t0 = time.perf_counter()
    # 临时把 sys.argv 切到最小（保留 [0]），避免把 runner 的 --verbose/--only/--skip 透传给子模块
    saved_argv = sys.argv
    extra_argv = [saved_argv[0]]
    if root is not None and name in ROOT_AWARE_CHECKERS:
        # 把 runner 的 --root 透传给项目根相关的子 checker；其余子 checker
        # （schema 三件套 + check_rules_json）走各自的默认/--path 路径，不受影响。
        extra_argv += ["--root", str(root)]
    fixture_path = _resolve_schema_fixture(name, root)
    if fixture_path is not None:
        # 子 checker 走 import 路径调用，stdin.isatty() 会是 True；
        # 不注入 --path 就会打印 ⊘ 跳过。这违背 runner "默认 7/7 跑通" 的承诺。
        extra_argv += ["--path", str(fixture_path)]
    sys.argv = extra_argv
    try:
        rc = mod.main()
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ {name}: 异常退出 — {exc}")
        return False, time.perf_counter() - t0
    finally:
        sys.argv = saved_argv
    elapsed = time.perf_counter() - t0

    passed = rc == 0
    icon = "✓" if passed else "✗"
    print(f"  {icon} {name} ({elapsed:.2f}s)")
    if not passed and not verbose:
        print(f"    （子模块详细输出已在上方打印）")
    return passed, elapsed


def main():
    parser = argparse.ArgumentParser(description="串跑 20 个 checker(7 V1.0+8 V1.1+1 V1.1.1+4 V1.1.2 借鉴)；任何失败 → 退出码 1")
    parser.add_argument("--verbose", action="store_true", help="打印每个 checker 的详细输出")
    parser.add_argument("--only", help="只跑指定 checker（逗号分隔；与 --skip 互斥）")
    parser.add_argument("--skip", help="跳过指定 checker（逗号分隔）")
    parser.add_argument(
        "--root",
        help="项目根路径；透传给接受 --root 的子 checker（check_conventions / "
        "check_agents_consistency / check_state_machine_legality）。省略 = 当前工作目录",
        default=None,
    )
    args = parser.parse_args()

    # 若用户给了 --root，先 resolve 一次并校验存在；存在则透传，不存在则提前报错。
    root_path: Path | None = None
    if args.root is not None:
        root_path = Path(args.root).resolve()
        if not root_path.exists():
            print(f"[ERR] --root 路径不存在: {root_path}", file=sys.stderr)
            return 2

    targets = list(CHECKER_MODULES)
    if args.only:
        only_set = {x.strip() for x in args.only.split(",") if x.strip()}
        targets = [m for m in targets if m in only_set]
    if args.skip:
        skip_set = {x.strip() for x in args.skip.split(",") if x.strip()}
        targets = [m for m in targets if m not in skip_set]

    print(f"=== check_all: 串跑 {len(targets)} 个 checker ===")
    if root_path is not None:
        print(f"  --root = {root_path}")
    if not targets:
        print("  （无目标 checker；请检查 --only/--skip）")
        return 1

    passed_count = 0
    failed = []
    for name in targets:
        ok, _ = _run_one(name, args.verbose, root_path)
        if ok:
            passed_count += 1
        else:
            failed.append(name)

    total = len(targets)
    print()
    print("=== 汇总 ===")
    print(f"  通过: {passed_count} / {total}")
    if failed:
        print(f"  失败: {', '.join(failed)}")
        return 1
    print("  ✓ 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
