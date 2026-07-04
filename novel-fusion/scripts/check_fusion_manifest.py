# Co-Authored-By: Claude <noreply@anthropic.com>
"""check_fusion_manifest.py — 校验 novel-fusion 各 package 的 fusion-manifest.json。

Purpose
-------
对 `novel-fusion/packages/*/fusion-manifest.json` 跑 10 条静态校验(详见
`docs/fusion-manifest.schema.md` §7)。每个 manifest 独立打分;最后聚合退出码。

Usage
-----
    python scripts/check_fusion_manifest.py [--root novel-fusion/] [--verbose]

Exit codes
----------
    0  全部通过
    1  --root 路径不存在
    2  packages/ 下未发现任何 fusion-manifest.json
    3  R1 schema_valid 失败(顶层 / 必填字段缺失或类型不匹配)
    4  R3 license_compatible 失败(copyleft 协议 + 非 none/idea-only)
    5  R5 qg_weights_sum_to_one 失败(weight 之和偏离 1.0 超过 ±0.05)
    6  R8 rules_path_resolvable 失败(configuration[].rules_path 不以
       15 个 top-level key 之一开头)
    7  其他多规则失败(目前覆盖 R2 / R4 / R7 / R9 / R10)

References
----------
- docs/fusion-manifest.schema.md §7 (10 CHECKED_RULES 列表 + 失败判定)
- scripts/check_fusion_metadata.py(V1.1 fusion 任务级 metadata 校验,本 checker
  聚焦 manifest 本身而非任务侧 binding)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# 常量:与 docs/fusion-manifest.schema.md §7 严格对齐
# ---------------------------------------------------------------------------

CHECKED_RULES = [
    "schema_valid",                  # R1
    "layer_qg_coupling",             # R2
    "license_compatible",            # R3
    "deps_version_resolved",         # R4
    "qg_weights_sum_to_one",         # R5
    "source_aggregate_hash_matches", # R6(warning-only)
    "rollback_vector_format",        # R7
    "rules_path_resolvable",         # R8
    "fixtures_aligned_with_runner",  # R9
    "audit_metadata_complete",       # R10
]

# R1:manifest 顶层必填字段(对应 schema §2 必填节)
REQUIRED_TOP_FIELDS = (
    "schema_version",
    "package",
    "license",
    "lineage",
    "dependencies",
    "quality_gates",
    "configuration",
    "rollback",
    "tests",
    "audit",
)

# R3:copyleft 类 SPDX;命中后必须 reuse ∈ {none, idea-only}
COPYLEFT_SPDX_PREFIXES = (
    "AGPL",
    "GPL",
    "SSPL",
    "BSL",
)
COMPATIBLE_REUSE_MODES = {"none", "idea-only"}

# R4:semver 校验(与 check_rules_json.py 同源,X.Y.Z)
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")

# R5:quality_gates weight 之和容差
WEIGHT_TOLERANCE = 0.05

# R7:rollback.vector 正则
ROLLBACK_VECTOR_PATTERN = re.compile(r"^executor:snapshot:rollback_to:[A-Za-z0-9-]+$")

# R8:configuration[].rules_path 合法 top-level key(15 个,与 .claude/rules.json §1 对齐)
RULES_PATH_TOP_LEVEL_KEYS = frozenset({
    "cost",
    "evolution_factory",
    "harness",
    "graphify",
    "pain",
    "pain_grade",
    "archive_wakeup",
    "skill_level",
    "quota",
    "l1_param",
    "l3_admission",
    "l3_canary",
    "stop_loss",
    "circuit_breaker",
    "auto_archive",
})

# R9:tests.fixtures[].fixture_path 必须匹配此模式(相对 scripts/__fixtures__/)
FIXTURE_PATH_PATTERN = re.compile(r"^scripts/__fixtures__/.+\.json$")


# ---------------------------------------------------------------------------
# 单 manifest 校验(返回 (errors, warnings))
# ---------------------------------------------------------------------------

def validate_manifest(manifest: object) -> tuple[list[str], list[str]]:
    """校验单个 fusion-manifest.json。返回 (errors, warnings)。"""
    errors: list[tuple[str, str]] = []  # (rule_id, message)
    warnings: list[tuple[str, str]] = []

    # R1:schema_valid —— 顶层必填 + 类型
    r1_errors = _check_schema_valid(manifest)
    for msg in r1_errors:
        errors.append(("schema_valid", msg))
    if r1_errors:
        # R1 失败后所有下游 rule 都拿不到正确结构,直接 short-circuit
        return _finalize(errors, warnings), warnings

    # R2:layer_qg_coupling
    for msg in _check_layer_qg_coupling(manifest):
        errors.append(("layer_qg_coupling", msg))

    # R3:license_compatible
    for msg in _check_license_compatible(manifest):
        errors.append(("license_compatible", msg))

    # R4:deps_version_resolved
    for msg in _check_deps_version_resolved(manifest):
        errors.append(("deps_version_resolved", msg))

    # R5:qg_weights_sum_to_one
    for msg in _check_qg_weights_sum_to_one(manifest):
        errors.append(("qg_weights_sum_to_one", msg))

    # R6:source_aggregate_hash_matches (warning-only,stub 期不报错)
    for msg in _check_source_aggregate_hash_matches(manifest):
        warnings.append(("source_aggregate_hash_matches", msg))

    # R7:rollback_vector_format
    for msg in _check_rollback_vector_format(manifest):
        errors.append(("rollback_vector_format", msg))

    # R8:rules_path_resolvable
    for msg in _check_rules_path_resolvable(manifest):
        errors.append(("rules_path_resolvable", msg))

    # R9:fixtures_aligned_with_runner
    for msg in _check_fixtures_aligned_with_runner(manifest):
        errors.append(("fixtures_aligned_with_runner", msg))

    # R10:audit_metadata_complete
    for msg in _check_audit_metadata_complete(manifest):
        errors.append(("audit_metadata_complete", msg))

    return _finalize(errors, warnings), warnings


def _finalize(
    errors: list[tuple[str, str]],
    warnings: list[tuple[str, str]],
) -> list[str]:
    """把 (rule_id, message) 列表摊平成单行字符串,按 rule 顺序排列。"""
    by_rule: dict[str, list[str]] = {}
    for rule_id, msg in errors:
        by_rule.setdefault(rule_id, []).append(msg)
    flat: list[str] = []
    for rule_id in CHECKED_RULES:
        if rule_id in by_rule:
            for msg in by_rule[rule_id]:
                flat.append(f"[{rule_id}] {msg}")
    return flat


# ---------------------------------------------------------------------------
# 各规则实现
# ---------------------------------------------------------------------------

def _check_schema_valid(manifest: object) -> list[str]:
    """R1:顶层必填字段 + 关键子结构类型。"""
    errs: list[str] = []
    if not isinstance(manifest, dict):
        return [f"manifest 顶层必须是 JSON object,实际是 {type(manifest).__name__}"]

    for field in REQUIRED_TOP_FIELDS:
        if field not in manifest:
            errs.append(f"缺必填顶层字段: {field}")

    # 关键子结构类型(其他 rule 依赖)
    if not isinstance(manifest.get("lineage"), list):
        errs.append("lineage 必须是 array")
    if not isinstance(manifest.get("dependencies"), dict):
        errs.append("dependencies 必须是 object")
    if not isinstance(manifest.get("quality_gates"), dict):
        errs.append("quality_gates 必须是 object")
    if not isinstance(manifest.get("configuration"), list):
        errs.append("configuration 必须是 array")
    if not isinstance(manifest.get("rollback"), dict):
        errs.append("rollback 必须是 object")
    if not isinstance(manifest.get("tests"), dict):
        errs.append("tests 必须是 object")
    if not isinstance(manifest.get("audit"), dict):
        errs.append("audit 必须是 object")
    if not isinstance(manifest.get("license"), dict):
        errs.append("license 必须是 object")

    return errs


def _check_layer_qg_coupling(manifest: dict) -> list[str]:
    """R2:L5 必含 ≥3 个 novelforge dim;L2.foreshadow-progress 必用 rule-linter。"""
    errs: list[str] = []

    # L5 novelforge dims 检查(嵌套在 quality_gates.dimensions 或顶层 L5_dims)
    # 优先读 quality_gates.L5_dims(显式声明),fallback 到 quality_gates.dimensions
    # 中带 novelforge tag 的条目(兼容早期 draft)
    qg = manifest.get("quality_gates", {})
    l5_dims: list[str] = []
    if isinstance(qg.get("L5_dims"), list):
        l5_dims = [str(d) for d in qg["L5_dims"] if isinstance(d, str)]
    else:
        dims = qg.get("dimensions", [])
        if isinstance(dims, list):
            l5_dims = [
                d.get("name", "")
                for d in dims
                if isinstance(d, dict) and d.get("layer") == "L5"
                and "novelforge" in (d.get("tags") or [])
            ]
    if len(l5_dims) < 3:
        errs.append(
            f"L5 novelforge dims 至少 3 个,实际 {len(l5_dims)}: {l5_dims}"
        )

    # L2.foreshadow-progress 必须用 rule-linter
    l2_cfg = manifest.get("L2", {})
    if not isinstance(l2_cfg, dict):
        return errs
    foreshadow = l2_cfg.get("foreshadow-progress")
    if not isinstance(foreshadow, dict):
        errs.append("L2.foreshadow-progress 缺失或非 object")
        return errs
    linter = foreshadow.get("linter")
    if linter != "rule-linter":
        errs.append(
            f"L2.foreshadow-progress.linter 必须是 'rule-linter',实际 {linter!r}"
        )
    return errs


def _check_license_compatible(manifest: dict) -> list[str]:
    """R3:copyleft 协议必须 reuse ∈ {none, idea-only}。

    三个 sub-rule(同源报错):
    - R3.a(顶层 license)∶ spdx_id ∈ {AGPL, GPL, SSPL, BSL} → reuse 必须 ∈ {none, idea-only}。
    - R3.b(lineage[].license)∶ spdx_id == "UNKNOWN"(case-insensitive)
      且 license.compatible != true → reuse 必须 ∈ {none, idea-only}。
      防 UNKNOWN-spdx 项目(Long-Novel-GPT / xt-webnovel-writing / autonovel)
      的 snippet 复用被静默放行。
    - R3.c(lineage[].license)∶ spdx_id 以 "AGPL-" 开头
      且 license.commercial_license_obtained == true → 豁免(R3 不触发)。
      允许 NovelForge / AI-NWA 等 AGPL+commercial 双重授权项目付费复用。
    """
    errs: list[str] = []

    # R3.a:顶层 license copyleft 检查(沿用原 R3 行为)
    license_info = manifest.get("license", {})
    spdx_id = license_info.get("spdx_id", "")
    reuse = license_info.get("reuse", "")
    is_copyleft = any(spdx_id.startswith(p) for p in COPYLEFT_SPDX_PREFIXES)
    if is_copyleft and reuse not in COMPATIBLE_REUSE_MODES:
        errs.append(
            f"license.spdx_id={spdx_id!r} 属 copyleft,但 reuse={reuse!r} "
            f"不在 {{none, idea-only}} 内"
        )

    # R3.b / R3.c:lineage[].license 逐条校验
    lineage = manifest.get("lineage", [])
    if isinstance(lineage, list):
        for idx, item in enumerate(lineage):
            if not isinstance(item, dict):
                continue
            item_license = item.get("license")
            if not isinstance(item_license, dict):
                continue
            item_spdx_raw = item_license.get("spdx_id", "")
            if not isinstance(item_spdx_raw, str) or not item_spdx_raw:
                continue
            item_spdx_upper = item_spdx_raw.upper()
            item_reuse = item.get("reuse", "")
            compatible = item_license.get("compatible", None)
            commercial_obtained = item_license.get(
                "commercial_license_obtained", False
            )

            # R3.c:AGPL-* + commercial_license_obtained → 豁免
            if item_spdx_upper.startswith("AGPL-") and commercial_obtained is True:
                continue

            # R3.b:UNKNOWN spdx + compatible != true → 必须 {none, idea-only}
            if item_spdx_upper == "UNKNOWN" and compatible is not True:
                if item_reuse not in COMPATIBLE_REUSE_MODES:
                    errs.append(
                        f"lineage[{idx}].license.spdx_id={item_spdx_raw!r} "
                        f"(无 LICENSE)且 compatible={compatible!r} != true,"
                        f"但 reuse={item_reuse!r} 不在 {{none, idea-only}} 内"
                    )

    return errs


def _check_deps_version_resolved(manifest: dict) -> list[str]:
    """R4:dependencies.modules[].min_version 必须合法 semver。"""
    deps = manifest.get("dependencies", {})
    modules = deps.get("modules", [])
    if not isinstance(modules, list):
        return ["dependencies.modules 必须是 array"]
    errs: list[str] = []
    for idx, mod in enumerate(modules):
        if not isinstance(mod, dict):
            errs.append(f"dependencies.modules[{idx}] 不是 object")
            continue
        version = mod.get("min_version")
        if not isinstance(version, str) or not SEMVER_PATTERN.match(version):
            errs.append(
                f"dependencies.modules[{idx}].min_version={version!r} 不是合法 semver"
            )
    return errs


def _check_qg_weights_sum_to_one(manifest: dict) -> list[str]:
    """R5:quality_gates.dimensions[].weight 之和 ≈ 1.0(±0.05)。"""
    qg = manifest.get("quality_gates", {})
    dims = qg.get("dimensions", [])
    if not isinstance(dims, list):
        return ["quality_gates.dimensions 必须是 array"]
    weights: list[float] = []
    for idx, d in enumerate(dims):
        if not isinstance(d, dict):
            continue
        w = d.get("weight")
        if isinstance(w, (int, float)):
            weights.append(float(w))
        else:
            return [f"quality_gates.dimensions[{idx}].weight 必须是 number"]
    total = sum(weights)
    if abs(total - 1.0) > WEIGHT_TOLERANCE:
        return [
            f"quality_gates.dimensions[].weight 之和={total:.3f},"
            f"偏离 1.0 超过 ±{WEIGHT_TOLERANCE}"
        ]
    return []


def _check_source_aggregate_hash_matches(manifest: dict) -> list[str]:
    """R6:audit.source_aggregate_hash == sha256(sorted lineage.commit_sha joined by \\n)。

    仅产生 warning:stub manifest 用 `<stub>` commit SHA,本规则待 Phase 1
    替换为完整 jsonschema + 真实 lineage 后再升级为 error。
    """
    lineage = manifest.get("lineage", [])
    if not isinstance(lineage, list):
        return ["lineage 不是 array,跳过 hash 校验"]
    commit_shas: list[str] = []
    for idx, item in enumerate(lineage):
        if not isinstance(item, dict):
            continue
        sha = item.get("commit_sha")
        if isinstance(sha, str):
            commit_shas.append(sha)
    expected = hashlib.sha256("\n".join(sorted(commit_shas)).encode("utf-8")).hexdigest()
    audit = manifest.get("audit", {})
    actual = audit.get("source_aggregate_hash", "")
    # stub 期:<stub> 占位直接跳过
    if any(s == "<stub>" for s in commit_shas):
        return [
            f"lineage 含 <stub> commit_sha,跳过 R6(Phase 1 后启用);"
            f"声明的 audit.source_aggregate_hash={actual!r}"
        ]
    if actual != expected:
        return [
            f"audit.source_aggregate_hash={actual!r} 与期望 sha256={expected!r} 不一致"
        ]
    return []


def _check_rollback_vector_format(manifest: dict) -> list[str]:
    """R7:rollback.vector 匹配 ^executor:snapshot:rollback_to:[A-Za-z0-9-]+$。"""
    rollback = manifest.get("rollback", {})
    vec = rollback.get("vector", "")
    if not isinstance(vec, str) or not ROLLBACK_VECTOR_PATTERN.match(vec):
        return [
            f"rollback.vector={vec!r} 不匹配 {ROLLBACK_VECTOR_PATTERN.pattern}"
        ]
    return []


def _check_rules_path_resolvable(manifest: dict) -> list[str]:
    """R8:configuration[].rules_path 必须以 15 个 top-level key 之一开头。"""
    cfg = manifest.get("configuration", [])
    if not isinstance(cfg, list):
        return ["configuration 不是 array"]
    errs: list[str] = []
    for idx, item in enumerate(cfg):
        if not isinstance(item, dict):
            errs.append(f"configuration[{idx}] 不是 object")
            continue
        rules_path = item.get("rules_path", "")
        if not isinstance(rules_path, str) or not rules_path:
            errs.append(f"configuration[{idx}].rules_path 缺失或非 string")
            continue
        head = rules_path.split(".", 1)[0]
        if head not in RULES_PATH_TOP_LEVEL_KEYS:
            errs.append(
                f"configuration[{idx}].rules_path={rules_path!r} 的 top-level "
                f"key={head!r} 不在 {sorted(RULES_PATH_TOP_LEVEL_KEYS)} 内"
            )
    return errs


def _check_fixtures_aligned_with_runner(manifest: dict) -> list[str]:
    """R9:tests.fixtures[].fixture_path 必须匹配 scripts/__fixtures__/<...>.json 模式。"""
    tests = manifest.get("tests", {})
    fixtures = tests.get("fixtures", [])
    if not isinstance(fixtures, list):
        return ["tests.fixtures 不是 array"]
    errs: list[str] = []
    for idx, f in enumerate(fixtures):
        if not isinstance(f, dict):
            errs.append(f"tests.fixtures[{idx}] 不是 object")
            continue
        path = f.get("fixture_path", "")
        if not isinstance(path, str) or not FIXTURE_PATH_PATTERN.match(path):
            errs.append(
                f"tests.fixtures[{idx}].fixture_path={path!r} 不匹配 "
                f"{FIXTURE_PATH_PATTERN.pattern}"
            )
    return errs


def _check_audit_metadata_complete(manifest: dict) -> list[str]:
    """R10:audit.{fused_at,last_verified_at,source_aggregate_hash} 三件套齐全。"""
    audit = manifest.get("audit", {})
    missing = [
        f
        for f in ("fused_at", "last_verified_at", "source_aggregate_hash")
        if not audit.get(f)
    ]
    if missing:
        return [f"audit 缺字段: {', '.join(missing)}"]
    return []


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def _discover_manifests(packages_dir: Path) -> list[Path]:
    """扫 packages/*/fusion-manifest.json + agent-pool 下的 agents/*/fusion-manifest.json,按路径排序。"""
    if not packages_dir.exists():
        return []
    manifests: list[Path] = sorted(packages_dir.glob("*/fusion-manifest.json"))
    # 嵌套:L4 InkOS agents 位于 packages/agent-pool/agents/<name>/fusion-manifest.json
    agent_pool_agents = packages_dir / "agent-pool" / "agents"
    if agent_pool_agents.is_dir():
        manifests.extend(sorted(agent_pool_agents.glob("*/fusion-manifest.json")))
    return manifests


def _format_rule_status(rule_id: str, errors: list[str], warnings: list[str]) -> str:
    """单 rule 的状态行(verbose 模式用)。"""
    err_count = sum(1 for e in errors if e.startswith(f"[{rule_id}]"))
    warn_count = sum(1 for w in warnings if w.startswith(f"[{rule_id}]"))
    if err_count:
        return f"  ✗ {rule_id} ({err_count} error)"
    if warn_count:
        return f"  ⚠ {rule_id} ({warn_count} warning)"
    return f"  ✓ {rule_id}"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 novel-fusion 各 package 的 fusion-manifest.json"
    )
    parser.add_argument(
        "--root",
        default="novel-fusion/",
        help="novel-fusion 根路径;默认 'novel-fusion/'(项目根 cwd)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="打印每个 manifest 的逐 rule 状态",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"[ERR] --root 路径不存在: {root}", file=sys.stderr)
        return 1

    packages_dir = root / "packages"
    manifests = _discover_manifests(packages_dir)
    if not manifests:
        print(
            f"[ERR] {packages_dir} 下未发现任何 fusion-manifest.json",
            file=sys.stderr,
        )
        return 2

    print(f"=== check_fusion_manifest: 发现 {len(manifests)} 个 manifest ===")

    # 跨 manifest 聚合:(rule_id, exit_code) → 出错次数
    rule_error_counts: dict[str, int] = {r: 0 for r in CHECKED_RULES}
    all_warnings: list[tuple[Path, str]] = []
    parsed_manifests = 0
    parse_failures = 0
    manifest_errors: list[tuple[Path, list[str]]] = []

    for mpath in manifests:
        print(f"\n  · {mpath.relative_to(root)}")
        try:
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
            parsed_manifests += 1
        except json.JSONDecodeError as exc:
            parse_failures += 1
            err = f"[schema_valid] JSON 解析失败: {exc}"
            rule_error_counts["schema_valid"] += 1
            manifest_errors.append((mpath, [err]))
            print(f"    {err}")
            continue

        errors, warnings = validate_manifest(manifest)
        manifest_errors.append((mpath, errors))

        # R6 warning-only
        for w in warnings:
            all_warnings.append((mpath, w))
            if args.verbose:
                print(f"    ⚠ {w}")

        # 统计 rule 失败数(从 errors 中按 [rule_id] 前缀归类)
        manifest_rule_errors: set[str] = set()
        for err in errors:
            for rule_id in CHECKED_RULES:
                if err.startswith(f"[{rule_id}]"):
                    rule_error_counts[rule_id] += 1
                    manifest_rule_errors.add(rule_id)
                    break

        if args.verbose:
            for rule_id in CHECKED_RULES:
                marker = "✗" if rule_id in manifest_rule_errors else "✓"
                # R6:即便没 error,只要有 warning 也提示一下
                has_warn = any(w.startswith(f"[{rule_id}]") for _, w in all_warnings)
                if rule_id == "source_aggregate_hash_matches" and has_warn and rule_id not in manifest_rule_errors:
                    marker = "⚠"
                print(f"    {marker} {rule_id}")

        if errors:
            for err in errors:
                print(f"    {err}")

    # 汇总
    print("\n=== 汇总 ===")
    print(f"  扫描 manifest 数: {len(manifests)}")
    print(f"  解析成功: {parsed_manifests}")
    if parse_failures:
        print(f"  解析失败: {parse_failures}")
    print(f"  规则失败数:")
    for rule_id in CHECKED_RULES:
        n = rule_error_counts.get(rule_id, 0)
        if n:
            print(f"    {rule_id}: {n}")
    if all_warnings:
        print(f"  警告: {len(all_warnings)} 条(R6 stub-phase caveat)")

    # 退出码决策
    rc = 0
    if rule_error_counts["schema_valid"]:
        rc = 3
    elif rule_error_counts["license_compatible"]:
        rc = 4
    elif rule_error_counts["qg_weights_sum_to_one"]:
        rc = 5
    elif rule_error_counts["rules_path_resolvable"]:
        rc = 6
    elif any(
        rule_error_counts[r]
        for r in ("layer_qg_coupling", "deps_version_resolved",
                  "rollback_vector_format", "fixtures_aligned_with_runner",
                  "audit_metadata_complete")
    ):
        rc = 7

    if rc == 0:
        print("  ✓ 全部通过")
    else:
        print(f"  ✗ 退出码 {rc}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())