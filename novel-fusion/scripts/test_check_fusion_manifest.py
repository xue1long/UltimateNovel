# Co-Authored-By: Claude <noreply@anthropic.com>
"""test_check_fusion_manifest.py — check_fusion_manifest.py 的最小测试集。

5 个测试,每个用 tmp_path fixture 构造一份 minimal/stub manifest;
runpy 调 checker 模块的 main() 并断言退出码。

仅依赖 pytest + stdlib,不依赖 jsonschema。
"""
from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

import pytest

# 让 checker 模块可被 import
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import check_fusion_manifest as cfm  # noqa: E402


# ---------------------------------------------------------------------------
# 工厂函数:构造一份最小合法 manifest + 测试用 patch 入口
# ---------------------------------------------------------------------------

def _minimal_valid_manifest(pkg_name: str = "memory") -> dict:
    """最小合法 manifest:R1..R10 全部通过(除 R6 会产生 stub warning,但 warning 不影响 rc)。"""
    return {
        "schema_version": "1.0.0",
        "package": {"name": pkg_name, "version": "0.1.0"},
        "license": {"spdx_id": "MIT", "reuse": "snippet"},
        "lineage": [
            {"skill_id": "src-A", "commit_sha": "<stub>", "layer": "L2"},
            {"skill_id": "src-B", "commit_sha": "<stub>", "layer": "L3"},
        ],
        "dependencies": {
            "modules": [
                {"name": "pypdf", "min_version": "3.0.0"},
                {"name": "requests", "min_version": "2.31.0"},
            ]
        },
        "quality_gates": {
            "L5_dims": ["novel_dim_a", "novel_dim_b", "novel_dim_c"],
            "dimensions": [
                {"name": "lint", "weight": 0.5, "layer": "L1"},
                {"name": "type_check", "weight": 0.5, "layer": "L1"},
            ],
        },
        "L2": {
            "foreshadow-progress": {"linter": "rule-linter", "enabled": True},
        },
        "configuration": [
            {"name": "cost_cap", "rules_path": "cost.cap_usd_per_day"},
            {"name": "quota", "rules_path": "quota.max_inflight"},
        ],
        "rollback": {
            "vector": "executor:snapshot:rollback_to:abc123",
            "snapshot_id": "snap-001",
        },
        "tests": {
            "fixtures": [
                {"name": "happy_path", "fixture_path": "scripts/__fixtures__/happy.json"},
                {"name": "error_path", "fixture_path": "scripts/__fixtures__/error.json"},
            ]
        },
        "audit": {
            "fused_at": "2026-07-03T00:00:00Z",
            "last_verified_at": "2026-07-03T00:00:00Z",
            "source_aggregate_hash": "deadbeef" * 8,  # stub 期,R6 只发 warning 不发 error
        },
    }


def _write_pkg(root: Path, pkg_name: str, manifest: dict) -> Path:
    """在 root/packages/<pkg_name>/fusion-manifest.json 写一份 manifest。"""
    pkg_dir = root / "packages" / pkg_name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    mpath = pkg_dir / "fusion-manifest.json"
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return mpath


def _run_checker(root: Path) -> int:
    """用 runpy 调 checker.main(),返回退出码。"""
    saved_argv = sys.argv
    sys.argv = ["check_fusion_manifest.py", "--root", str(root)]
    try:
        return int(cfm.main())
    finally:
        sys.argv = saved_argv


# ---------------------------------------------------------------------------
# 5 个测试用例
# ---------------------------------------------------------------------------

def test_no_manifests_returns_exit_2(tmp_path: Path) -> None:
    """packages/ 下无 fusion-manifest.json → 退出码 2。"""
    (tmp_path / "packages").mkdir()
    assert _run_checker(tmp_path) == 2


def test_valid_manifest_returns_exit_0(tmp_path: Path) -> None:
    """最小合法 manifest:R1..R10 全部通过 → 退出码 0。"""
    _write_pkg(tmp_path, "memory", _minimal_valid_manifest("memory"))
    assert _run_checker(tmp_path) == 0


def test_invalid_license_returns_exit_4(tmp_path: Path) -> None:
    """AGPL + reuse=snippet → R3 失败 → 退出码 4。"""
    m = _minimal_valid_manifest("pkg")
    m["license"] = {"spdx_id": "AGPL-3.0", "reuse": "snippet"}
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 4


def test_qg_weights_sum_too_far_returns_exit_5(tmp_path: Path) -> None:
    """quality_gates.dimensions weight 之和 = 1.5 → R5 失败 → 退出码 5。"""
    m = _minimal_valid_manifest("pkg")
    m["quality_gates"]["dimensions"] = [
        {"name": "lint", "weight": 0.5, "layer": "L1"},
        {"name": "type_check", "weight": 0.5, "layer": "L1"},
        {"name": "extra", "weight": 0.5, "layer": "L1"},  # 总和 1.5
    ]
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 5


def test_rules_path_unknown_top_level_returns_exit_6(tmp_path: Path) -> None:
    """configuration[].rules_path 以 'unknown.' 开头 → R8 失败 → 退出码 6。"""
    m = _minimal_valid_manifest("pkg")
    m["configuration"] = [
        {"name": "bogus", "rules_path": "unknown.field"},
    ]
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 6


def test_unknown_spdx_with_snippet_rejected(tmp_path: Path) -> None:
    """R3.b:lineage[].license.spdx_id="UNKNOWN" + compatible=false + reuse="snippet"
    → 无 LICENSE 文件项目若声明 snippet 复用 → HARD-reject → 退出码 4。"""
    m = _minimal_valid_manifest("pkg")
    m["lineage"] = [
        {
            "skill_id": "long-novel-gpt",
            "commit_sha": "<stub>",
            "layer": "L2",
            "license": {
                "spdx_id": "UNKNOWN",
                "evidence_path": "README.md",
                "compatible": False,
            },
            "reuse": "snippet",
            "notes": "无 LICENSE:snippet 复用应被 R3.b 拦截",
        },
    ]
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 4


def test_unknown_spdx_with_idea_only_passes(tmp_path: Path) -> None:
    """R3.b:lineage[].license.spdx_id="UNKNOWN" + compatible=false + reuse="idea-only"
    → 合法的 idea-only 复用 → 通过 → 退出码 0。"""
    m = _minimal_valid_manifest("pkg")
    m["lineage"] = [
        {
            "skill_id": "xt-webnovel-writing",
            "commit_sha": "<stub>",
            "layer": "L5",
            "license": {
                "spdx_id": "unknown",  # case-insensitive 测试
                "evidence_path": "README.md",
                "compatible": False,
            },
            "reuse": "idea-only",
            "notes": "无 LICENSE:仅借鉴 25 条款规则结构,idea-only 合规",
        },
    ]
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 0


def test_agpl_with_commercial_license_passes(tmp_path: Path) -> None:
    """R3.c:lineage[].license.spdx_id="AGPL-3.0-only" + commercial_license_obtained=true
    + reuse="full-file" → 双重授权项目付费复用 → 豁免 R3 → 退出码 0。"""
    m = _minimal_valid_manifest("pkg")
    m["lineage"] = [
        {
            "skill_id": "novelforge-agent",
            "commit_sha": "<stub>",
            "layer": "L1",
            "license": {
                "spdx_id": "AGPL-3.0-only",
                "evidence_path": "LICENSE",
                "compatible": False,
                "commercial_license_obtained": True,
            },
            "reuse": "full-file",
            "notes": "AGPL+commercial:已购买商业授权,full-file 复用合规",
        },
    ]
    _write_pkg(tmp_path, "pkg", m)
    assert _run_checker(tmp_path) == 0