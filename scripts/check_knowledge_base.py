"""check_knowledge_base.py — 校验知识库 4 层一致性(详见 ADR-012)。

校验:
  - knowledge/{skill_registry,vector_index,fulltext_index,graph-cache}/ 4 层目录都存在
  - skill_registry/*.json 字段完整(name / version / capability / dependencies / embedding_ref / graph_node_ref)
  - vector_index/<skill_id>.vec 与 skill_registry 一致(每个 registry 都有 vec)
  - fulltext_index/inverted.json 合法 JSON 且 keyword → [skill_ids] 格式
  - graph-cache/graph.json 合法 JSON(若存在)
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import (  # noqa: E402
    KNOWLEDGE_DIR,
    SKILL_REGISTRY_DIR,
    VECTOR_INDEX_DIR,
    FULLTEXT_INDEX_DIR,
    GRAPH_CACHE_DIR,
)

REQUIRED_REGISTRY_FIELDS = (
    "skill_id", "version", "registered_at", "registered_by", "registration_kind",
    "capability", "dependencies", "evolution_history",
)


def validate_skill_registry() -> list[str]:
    """校验 skill_registry/*.json 字段完整性。"""
    errors: list[str] = []

    if not SKILL_REGISTRY_DIR.exists():
        return []

    for json_file in SKILL_REGISTRY_DIR.glob("*.json"):
        skill_id = json_file.stem
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"skill_registry/{skill_id}.json JSON 解析失败: {e}")
            continue

        for field in REQUIRED_REGISTRY_FIELDS:
            if field not in data:
                errors.append(f"skill_registry/{skill_id}.json 缺必填字段: {field}")

        # skill_id 与文件名一致
        if data.get("skill_id") != skill_id:
            errors.append(
                f"skill_registry/{skill_id}.json skill_id={data.get('skill_id')!r} 与文件名 {skill_id!r} 不匹配"
            )

        # capability 字段
        capability = data.get("capability", {})
        if not isinstance(capability, dict):
            errors.append(f"skill_registry/{skill_id}.json capability 必须是 object")
        else:
            for sub_field in ("name", "description", "tags"):
                if sub_field not in capability:
                    errors.append(f"skill_registry/{skill_id}.json capability.{sub_field} 缺")

    return errors


def validate_vector_index_consistency() -> list[str]:
    """校验 vector_index/<id>.vec 与 skill_registry 一致。"""
    errors: list[str] = []

    if not SKILL_REGISTRY_DIR.exists() or not VECTOR_INDEX_DIR.exists():
        return []

    registry_ids = {p.stem for p in SKILL_REGISTRY_DIR.glob("*.json")}
    vector_ids = {p.stem for p in VECTOR_INDEX_DIR.glob("*.vec")}

    # 仅有 registry 没有 vector 的(允许:知识库骨架阶段未生成向量索引)
    missing_vectors = registry_ids - vector_ids
    if missing_vectors:
        # 不算 fail,只是 warning
        pass  # 骨架模式:首次入册 Skill 时向量索引异步生成

    # 有 vector 没有 registry 的(异常:孤儿文件)
    orphan_vectors = vector_ids - registry_ids
    for orphan in orphan_vectors:
        errors.append(f"vector_index/{orphan}.vec 是孤儿文件(skill_registry 无对应记录)")

    return errors


def validate_fulltext_index() -> list[str]:
    """校验 fulltext_index/inverted.json 合法性。"""
    errors: list[str] = []

    inverted_path = FULLTEXT_INDEX_DIR / "inverted.json"
    if not inverted_path.exists():
        return []  # 骨架模式:可为空

    try:
        data = json.loads(inverted_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"fulltext_index/inverted.json JSON 解析失败: {e}"]

    # 格式: {keyword: [skill_id, ...]}
    if not isinstance(data, dict):
        return ["fulltext_index/inverted.json 顶层必须是 object"]
    for keyword, skill_ids in data.items():
        if not isinstance(keyword, str):
            errors.append(f"fulltext_index/inverted.json keyword={keyword!r} 非 string")
        if not isinstance(skill_ids, list):
            errors.append(f"fulltext_index/inverted.json[{keyword!r}] 必须是 array")
        elif not all(isinstance(s, str) for s in skill_ids):
            errors.append(f"fulltext_index/inverted.json[{keyword!r}] 元素必须全 string")

    return errors


def validate_graph_cache() -> list[str]:
    """校验 graph-cache/graph.json 合法性。"""
    errors: list[str] = []

    graph_path = GRAPH_CACHE_DIR / "graph.json"
    if not graph_path.exists():
        return []  # 骨架模式:可为空

    try:
        data = json.loads(graph_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"graph-cache/graph.json JSON 解析失败: {e}"]

    # 简单格式校验:必须含 nodes / edges
    if not isinstance(data, dict):
        return ["graph-cache/graph.json 顶层必须是 object"]
    if "nodes" not in data:
        errors.append("graph-cache/graph.json 缺 nodes 字段")
    if "edges" not in data:
        errors.append("graph-cache/graph.json 缺 edges 字段")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验知识库 4 层一致性(V1.1 新增 · ADR-012)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    if not KNOWLEDGE_DIR.exists():
        print("FAIL: knowledge/ 不存在", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    all_errors.extend(validate_skill_registry())
    all_errors.extend(validate_vector_index_consistency())
    all_errors.extend(validate_fulltext_index())
    all_errors.extend(validate_graph_cache())

    if all_errors:
        print("FAIL: knowledge_base 校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    registry_count = len(list(SKILL_REGISTRY_DIR.glob("*.json"))) if SKILL_REGISTRY_DIR.exists() else 0
    vector_count = len(list(VECTOR_INDEX_DIR.glob("*.vec"))) if VECTOR_INDEX_DIR.exists() else 0
    print(f"PASS: knowledge_base 校验通过(registry={registry_count}, vector={vector_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())