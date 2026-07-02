"""check_workflow_json.py — 校验 workflow_config/ 下 JSON 文件合法性。

V1.1 新增(详见 ADR-009 §"Workflow Builder"):

校验 workflow_config/<workflow_id>/ 目录下:
  - definition.json 必含 workflow_id / version / nodes / edges / config / error_handlers
  - 所有 nodes[].id 唯一
  - 所有 edges[].from / edges[].to 都在 nodes 中存在(无悬空)
  - definition 是 DAG(无循环边;循环用 loop 节点类型实现)
  - 每个节点的 on_error 字段明确
  - bindings.json 非空,每个节点都绑定 skill_id + skill_version
  - versions.json 含 versions 数组
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_paths import WORKFLOW_CONFIG_DIR  # noqa: E402

REQUIRED_DEFINITION_FIELDS = (
    "workflow_id", "version", "nodes", "edges", "config", "error_handlers",
)

VALID_NODE_TYPES = {"skill", "control", "branch", "parallel", "loop", "transform"}


def _is_dag(nodes: list, edges: list) -> tuple[bool, str]:
    """简单 DFS 检测环。返回 (is_dag, reason)。"""
    # 节点 id 集合
    node_ids = {n["id"] for n in nodes if "id" in n}
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for edge in edges:
        if edge.get("from") in node_ids and edge.get("to") in node_ids:
            adj[edge["from"]].append(edge["to"])

    WHITE, GRAY, BLACK = 0, 1, 2
    color = {nid: WHITE for nid in node_ids}

    def dfs(node: str) -> bool:
        color[node] = GRAY
        for nxt in adj[node]:
            if color[nxt] == GRAY:
                return False  # 环
            if color[nxt] == WHITE and not dfs(nxt):
                return False
        color[node] = BLACK
        return True

    for nid in node_ids:
        if color[nid] == WHITE:
            if not dfs(nid):
                return False, "definition 含循环边(违反 DAG)"
    return True, ""


def validate_workflow(workflow_dir: Path) -> list[str]:
    errors: list[str] = []
    workflow_id = workflow_dir.name

    # definition.json
    definition_path = workflow_dir / "definition.json"
    if not definition_path.exists():
        return [f"[{workflow_id}] definition.json 缺失"]

    try:
        definition = json.loads(definition_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"[{workflow_id}] definition.json JSON 解析失败: {e}"]

    # 必含字段
    for field in REQUIRED_DEFINITION_FIELDS:
        if field not in definition:
            errors.append(f"[{workflow_id}] definition.json 缺必填字段: {field}")

    nodes = definition.get("nodes", [])
    edges = definition.get("edges", [])

    if not isinstance(nodes, list) or len(nodes) == 0:
        errors.append(f"[{workflow_id}] nodes 必须是非空 array")
    if not isinstance(edges, list):
        errors.append(f"[{workflow_id}] edges 必须是 array")

    # 节点 id 唯一
    node_ids = [n.get("id") for n in nodes]
    if len(node_ids) != len(set(node_ids)):
        errors.append(f"[{workflow_id}] nodes[].id 不唯一: {node_ids}")

    # 节点类型合法
    for n in nodes:
        if n.get("type") not in VALID_NODE_TYPES:
            errors.append(
                f"[{workflow_id}] 节点 {n.get('id')!r} type={n.get('type')!r} 非法,"
                f"合法值 = {sorted(VALID_NODE_TYPES)}"
            )

    # 边不悬空
    node_id_set = set(node_ids)
    for e in edges:
        if e.get("from") not in node_id_set:
            errors.append(f"[{workflow_id}] edge.from={e.get('from')!r} 悬空(节点不存在)")
        if e.get("to") not in node_id_set:
            errors.append(f"[{workflow_id}] edge.to={e.get('to')!r} 悬空(节点不存在)")

    # DAG 校验
    if not errors:  # 仅当基本字段齐了再校验 DAG
        is_dag, reason = _is_dag(nodes, edges)
        if not is_dag:
            errors.append(f"[{workflow_id}] {reason}(循环请用 'loop' 节点类型实现)")

    # 每个节点的 on_error 字段
    for n in nodes:
        if "on_error" not in n:
            errors.append(f"[{workflow_id}] 节点 {n.get('id')!r} 缺 on_error 字段")

    # bindings.json
    bindings_path = workflow_dir / "bindings.json"
    if not bindings_path.exists():
        errors.append(f"[{workflow_id}] bindings.json 缺失")
    else:
        try:
            bindings = json.loads(bindings_path.read_text(encoding="utf-8"))
            binding_map = bindings.get("bindings", {})
            if not binding_map:
                errors.append(f"[{workflow_id}] bindings.json bindings 字段为空")
            else:
                # 每个节点都绑定
                for node_id in node_ids:
                    if node_id not in binding_map:
                        errors.append(f"[{workflow_id}] bindings 缺节点 {node_id!r}")
                # 每个绑定都含 skill_id + skill_version
                for node_id, b in binding_map.items():
                    if "skill_id" not in b:
                        errors.append(f"[{workflow_id}] bindings[{node_id!r}] 缺 skill_id")
                    if "skill_version" not in b:
                        errors.append(f"[{workflow_id}] bindings[{node_id!r}] 缺 skill_version")
        except json.JSONDecodeError as e:
            errors.append(f"[{workflow_id}] bindings.json JSON 解析失败: {e}")

    # versions.json
    versions_path = workflow_dir / "versions.json"
    if not versions_path.exists():
        errors.append(f"[{workflow_id}] versions.json 缺失(可选但建议)")
    else:
        try:
            versions = json.loads(versions_path.read_text(encoding="utf-8"))
            if "versions" not in versions or not isinstance(versions["versions"], list):
                errors.append(f"[{workflow_id}] versions.json versions 字段必须是 array")
        except json.JSONDecodeError as e:
            errors.append(f"[{workflow_id}] versions.json JSON 解析失败: {e}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 workflow_config/ 下 JSON 文件合法性(V1.1 新增)"
    )
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    if not WORKFLOW_CONFIG_DIR.exists():
        print("PASS: workflow_config/ 不存在(无工作流),跳过校验")
        return 0

    workflow_dirs = [d for d in WORKFLOW_CONFIG_DIR.iterdir() if d.is_dir()]
    if not workflow_dirs:
        print("PASS: workflow_config/ 下无工作流,跳过校验")
        return 0

    all_errors: list[str] = []
    checked_count = 0
    for workflow_dir in workflow_dirs:
        errs = validate_workflow(workflow_dir)
        if errs:
            all_errors.extend(errs)
        else:
            checked_count += 1

    if all_errors:
        print("FAIL: workflow JSON 校验失败:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: workflow JSON 校验通过({checked_count} 个工作流)")
    return 0


if __name__ == "__main__":
    sys.exit(main())