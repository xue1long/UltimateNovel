"""factory_paths.py - Factory 子系统路径常量集中管理。

V1.1 引入(详见 ADR-011 skill_repo 三级目录 + ADR-012 知识库 4 层架构)。

所有 Factory Agent / Checker / Registry / Warehouse 操作 .workspaces/
内路径时,统一从这里 import,避免路径字符串散落各处。

双模式兼容:
- Claude Code 模式:`.workspaces/skill-evolution/`(默认,本文件实现)
- Mavis 模式:`~/.mavis/agents/skill-evolution-shared/proactivity/`(保留 V1.0 路径)

切换方式:设置环境变量 `SKILL_EVOLUTION_FACTORY_PATHS_FILE` 指向另一份 JSON 即可。
"""
from __future__ import annotations
import json
import os
from pathlib import Path

# ============================================================
# 路径常量(单一来源,所有 Factory 模块从这里 import)
# ============================================================

# 根:workspaces 下的 skill-evolution 子目录
WORKSPACE_ROOT = Path(".workspaces/skill-evolution")

# V1.0 已存在的 4 个目录(全部沿用,不动)
TASKS_DIR = WORKSPACE_ROOT / "tasks"
TASKS_ARCHIVE_DIR = TASKS_DIR / "archive"
DRAFTS_DIR = WORKSPACE_ROOT / "drafts"
KNOWLEDGE_DIR = WORKSPACE_ROOT / "knowledge"  # V1.0 已存在,V1.1 填充
PROACTIVITY_DIR = WORKSPACE_ROOT / "proactivity"

# V1.1 新增 4 个目录(全部 gitignored,详见 ADR-011)
SKILL_REPO_DIR = WORKSPACE_ROOT / "skill_repo"
SKILL_REPO_RAW_DIR = SKILL_REPO_DIR / "raw"
SKILL_REPO_ITERATIONS_DIR = SKILL_REPO_DIR / "iterations"
SKILL_REPO_FUSED_DIR = SKILL_REPO_DIR / "fused"
# V1.1.0 M5 新增(ADR-016 auto_archive):四级目录的归档层
SKILL_REPO_DEPRECATED_DIR = SKILL_REPO_DIR / "_deprecated"
# 全局锁目录(置于 .locks/ 而非 .workspaces/ 内,以便跨 workspace 共享)
LOCKS_DIR = WORKSPACE_ROOT / ".locks"
# V1.1.0 M5 新增(ADR-016 auto_archive):四级目录的归档层
SKILL_REPO_DEPRECATED_DIR = SKILL_REPO_DIR / "_deprecated"
# 全局锁目录(置于 .locks/ 而非 .workspaces/ 内,以便跨 workspace 共享)
LOCKS_DIR = WORKSPACE_ROOT / ".locks"

SANDBOX_DIR = WORKSPACE_ROOT / "sandbox"

WORKFLOW_CONFIG_DIR = WORKSPACE_ROOT / "workflow_config"

EVOLUTION_LOG_DIR = WORKSPACE_ROOT / "evolution_log"

# V1.1 知识库 4 层(详见 ADR-012)
SKILL_REGISTRY_DIR = KNOWLEDGE_DIR / "skill_registry"
VECTOR_INDEX_DIR = KNOWLEDGE_DIR / "vector_index"
FULLTEXT_INDEX_DIR = KNOWLEDGE_DIR / "fulltext_index"
FUSION_CANDIDATES_DIR = KNOWLEDGE_DIR / "fusion_candidates"
WORKFLOW_PATTERNS_DIR = KNOWLEDGE_DIR / "workflow_patterns"
GRAPH_CACHE_DIR = KNOWLEDGE_DIR / "graph-cache"

# V1.1 集中路径配置文件(由本文件生成,可被覆盖)
FACTORY_PATHS_JSON = WORKSPACE_ROOT / "factory_paths.json"

# ============================================================
# 路径字典(用于序列化为 JSON / 给 frontmatter 引用)
# ============================================================

FACTORY_PATHS = {
    "version": "1.1.0",
    "workspace_root": str(WORKSPACE_ROOT),

    "v10_existing": {
        "tasks": str(TASKS_DIR),
        "tasks_archive": str(TASKS_ARCHIVE_DIR),
        "drafts": str(DRAFTS_DIR),
        "knowledge": str(KNOWLEDGE_DIR),
        "proactivity": str(PROACTIVITY_DIR),
    },

    "skill_repo": {
        "root": str(SKILL_REPO_DIR),
        "raw": str(SKILL_REPO_RAW_DIR),
        "iterations": str(SKILL_REPO_ITERATIONS_DIR),
        "fused": str(SKILL_REPO_FUSED_DIR),
        "deprecated": str(SKILL_REPO_DEPRECATED_DIR),
    },

    "locks": str(LOCKS_DIR),

    "sandbox": str(SANDBOX_DIR),

    "workflow_config": str(WORKFLOW_CONFIG_DIR),

    "evolution_log": str(EVOLUTION_LOG_DIR),

    "knowledge": {
        "skill_registry": str(SKILL_REGISTRY_DIR),
        "vector_index": str(VECTOR_INDEX_DIR),
        "fulltext_index": str(FULLTEXT_INDEX_DIR),
        "fusion_candidates": str(FUSION_CANDIDATES_DIR),
        "workflow_patterns": str(WORKFLOW_PATTERNS_DIR),
        "graph_cache": str(GRAPH_CACHE_DIR),
    },
}

# pre_write_hook ALLOWED_WRITE_PREFIXES 同步(V1.1 扩)
ALLOWED_WRITE_PREFIXES = (
    str(WORKSPACE_ROOT) + "/",
)


# ============================================================
# 工具函数
# ============================================================

def ensure_factory_dirs():
    """创建所有 Factory 目录(含 gitignored 的 V1.1 新增目录)。

    幂等:已存在的目录不会抛异常。
    部署脚本与 smoke test 启动时调用。
    """
    dirs_to_create = [
        TASKS_DIR,
        TASKS_ARCHIVE_DIR,
        DRAFTS_DIR,
        KNOWLEDGE_DIR,
        PROACTIVITY_DIR,

        SKILL_REPO_DIR,
        SKILL_REPO_RAW_DIR,
        SKILL_REPO_ITERATIONS_DIR,
        SKILL_REPO_FUSED_DIR,
        SKILL_REPO_DEPRECATED_DIR,

        LOCKS_DIR,

        SANDBOX_DIR,

        WORKFLOW_CONFIG_DIR,

        EVOLUTION_LOG_DIR,

        SKILL_REGISTRY_DIR,
        VECTOR_INDEX_DIR,
        FULLTEXT_INDEX_DIR,
        FUSION_CANDIDATES_DIR,
        WORKFLOW_PATTERNS_DIR,
        GRAPH_CACHE_DIR,
    ]
    for d in dirs_to_create:
        d.mkdir(parents=True, exist_ok=True)


def write_factory_paths_json(path=None):
    """把 FACTORY_PATHS 序列化为 JSON,方便外部读取(部署脚本/文档生成)。

    默认写到 .workspaces/skill-evolution/factory_paths.json。
    """
    target = Path(path) if path else FACTORY_PATHS_JSON
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(FACTORY_PATHS, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def get_skill_repo_path(skill_id, level, task_id=None, version=None):
    """生成 skill_repo/<level>/<skill_id>/... 路径(不创建,只返回)。

    Args:
        skill_id: e.g. "docx"
        level: "raw" | "iterations" | "fused"
        task_id: iterations/fused 必须;raw 不需要
        version: raw/<version>.md 需要;iterations/<from>-<to>.md 需要

    Returns:
        Path 对象(可能不存在,需调用方 mkdir)
    """
    if level == "raw":
        return SKILL_REPO_RAW_DIR / skill_id / f"{version}.md"
    elif level == "iterations":
        if not task_id:
            raise ValueError("iterations 必须传 task_id")
        return SKILL_REPO_ITERATIONS_DIR / skill_id / task_id
    elif level == "fused":
        if not task_id:
            raise ValueError("fused 必须传 task_id")
        return SKILL_REPO_FUSED_DIR / skill_id / task_id
    else:
        raise ValueError(f"未知 level: {level}")


def get_sandbox_path(task_id):
    """生成 sandbox/<task_id>/ 路径。"""
    return SANDBOX_DIR / task_id


def get_workflow_path(workflow_id):
    """生成 workflow_config/<workflow_id>/ 路径。"""
    return WORKFLOW_CONFIG_DIR / workflow_id


def get_evolution_log_path(date_str=None):
    """生成 evolution_log/<YYYY-MM-DD>.jsonl 路径(V1.0 单轨,已 deprecate)。

    date_str 不传则用今天(本地日期)。
    V1.1 起新写入请用 get_evolution_log_path_for_track(date_str, track)。
    """
    from datetime import datetime
    if date_str is None:
        date_str = datetime.now().strftime("%Y-%m-%d")
    return EVOLUTION_LOG_DIR / f"{date_str}.jsonl"


def get_evolution_log_path_for_track(date_str: str, track: str) -> Path:
    """新助手:按 track 生成 evolution_log 路径。track ∈ {"fault", "thought"}"""
    if track not in ("fault", "thought"):
        raise ValueError(f"未知 track: {track}")
    return EVOLUTION_LOG_DIR / f"{date_str}.{track}.jsonl"


def get_skill_registry_path(skill_id):
    """生成 knowledge/skill_registry/<skill_id>.json 路径。"""
    return SKILL_REGISTRY_DIR / f"{skill_id}.json"


def get_vector_index_path(skill_id):
    """生成 knowledge/vector_index/<skill_id>.vec 路径。"""
    return VECTOR_INDEX_DIR / f"{skill_id}.vec"


def get_deprecated_path(skill_id, archive_date, seq=None):
    """生成 _deprecated/<id>/<date>_<seq>/ 路径。

    seq=None 时扫目录算下个可用号(从 01 起,2 位零补)
    """
    if seq is None:
        existing = SKILL_REPO_DEPRECATED_DIR / skill_id
        if existing.exists():
            today_archives = [
                d for d in existing.iterdir()
                if d.is_dir() and d.name.startswith(archive_date) and '_' in d.name
            ]
            max_seq = 0
            for d in today_archives:
                try:
                    n = int(d.name.split('_')[-1])
                    if n > max_seq:
                        max_seq = n
                except ValueError:
                    pass
            seq = f"{max_seq + 1:02d}"
        else:
            seq = "01"
    elif isinstance(seq, int):
        seq = f"{seq:02d}"
    return SKILL_REPO_DEPRECATED_DIR / skill_id / f"{archive_date}_{seq}"


def get_skill_lock_path(skill_id):
    """生成 _deprecated/<id>/.lock 文件路径(Skill 级锁)。"""
    return SKILL_REPO_DEPRECATED_DIR / skill_id / ".lock"


def get_deprecated_path(skill_id, archive_date, seq=None):
    """生成 _deprecated/<id>/<date>_<seq>/ 路径。

    seq=None 时扫目录算下个可用号(从 01 起,2 位零补)
    """
    if seq is None:
        existing = SKILL_REPO_DEPRECATED_DIR / skill_id
        if existing.exists():
            today_archives = [
                d for d in existing.iterdir()
                if d.is_dir() and d.name.startswith(archive_date) and '_' in d.name
            ]
            max_seq = 0
            for d in today_archives:
                try:
                    n = int(d.name.split('_')[-1])
                    if n > max_seq:
                        max_seq = n
                except ValueError:
                    pass
            seq = f"{max_seq + 1:02d}"
        else:
            seq = "01"
    elif isinstance(seq, int):
        seq = f"{seq:02d}"
    return SKILL_REPO_DEPRECATED_DIR / skill_id / f"{archive_date}_{seq}"


def get_skill_lock_path(skill_id):
    """生成 _deprecated/<id>/.lock 文件路径(Skill 级锁)。"""
    return SKILL_REPO_DEPRECATED_DIR / skill_id / ".lock"


# ============================================================
# CLI 入口(check_factory_paths.py 调用这里)
# ============================================================

def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="Factory 子系统路径常量与目录管理"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ensure-dirs", help="创建所有 Factory 目录(幂等)")
    subparsers.add_parser("dump", help="打印 FACTORY_PATHS JSON 到 stdout")
    subparsers.add_parser("write-json", help="写到 .workspaces/skill-evolution/factory_paths.json")
    subparsers.add_parser("list-paths", help="列出所有 Factory 路径(人类可读)")

    args = parser.parse_args()

    if args.command == "ensure-dirs":
        ensure_factory_dirs()
        print(f"OK: Factory 目录已就绪 ({len(FACTORY_PATHS['v10_existing']) + len(FACTORY_PATHS['skill_repo']) + 4} 个)")
        return 0
    elif args.command == "dump":
        print(json.dumps(FACTORY_PATHS, ensure_ascii=False, indent=2))
        return 0
    elif args.command == "write-json":
        target = write_factory_paths_json()
        print(f"OK: 写入 {target}")
        return 0
    elif args.command == "list-paths":
        print("=== V1.0 已存在 ===")
        for k, v in FACTORY_PATHS["v10_existing"].items():
            print(f"  {k}: {v}")
        print("\n=== V1.1 skill_repo 三级 ===")
        for k, v in FACTORY_PATHS["skill_repo"].items():
            print(f"  {k}: {v}")
        print(f"\n=== V1.1 sandbox/workflows/evolution ===")
        print(f"  sandbox:       {FACTORY_PATHS['sandbox']}")
        print(f"  workflow:      {FACTORY_PATHS['workflow_config']}")
        print(f"  evolution_log: {FACTORY_PATHS['evolution_log']}")
        print("\n=== V1.1 知识库 4 层 ===")
        for k, v in FACTORY_PATHS["knowledge"].items():
            print(f"  {k}: {v}")
        return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())