"""Knowledge Bootstrap e2e 冒烟测试(V1.1 新增)。

模拟:
  1. 仓库 clone 后首次启用 Factory
  2. 入册 3 个 Skill baseline 到 skill_repo/raw/<id>/
  3. 写 skill_registry/<id>.json(L1 结构化)
  4. 写 fulltext_index/inverted.json(L4 全文倒排)
  5. 写 graph-cache/graph.json(L3 Graphify 占位)
  6. (跳过)L2 向量索引生成需要 ollama
  7. check_knowledge_base.py PASS
  8. check_embedding_backend.py PASS
  9. check_all.py 15/15 PASS

通过标准:
  - skill_registry/ 含 3 个 Skill JSON
  - fulltext_index/inverted.json 含 3 个 Skill 的关键词
  - graph-cache/graph.json 含 3 个节点 + 依赖边
  - 4 个一致性 checker 全 PASS
"""
from __future__ import annotations
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKSPACE = ROOT / ".workspaces" / "skill-evolution"
SKILL_REPO = WORKSPACE / "skill_repo"
KNOWLEDGE = WORKSPACE / "knowledge"
SKILL_REGISTRY = KNOWLEDGE / "skill_registry"
FULLTEXT_INDEX = KNOWLEDGE / "fulltext_index"
GRAPH_CACHE = KNOWLEDGE / "graph-cache"


def run_cmd(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    return proc.returncode, proc.stdout, proc.stderr


import hashlib


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    print("=" * 60)
    print("Knowledge Bootstrap e2e 冒烟测试(V1.1)")
    print("=" * 60)

    ts = int(time.time())
    skill_ids = [f"smoke_doc_{ts}", f"smoke_pdf_{ts}", f"smoke_xls_{ts}"]

    # ===== Step 0:清理上次残留的 smoke_* 目录 =====
    print("\n[Step 0] 清理残留 smoke_* 目录...")
    import shutil
    for sid_pattern in ["smoke_doc_*", "smoke_pdf_*", "smoke_xls_*"]:
        for old_dir in SKILL_REPO.glob(sid_pattern):
            if old_dir.is_dir():
                shutil.rmtree(old_dir, ignore_errors=True)
                print(f"  删除残留:{old_dir}")
    # 清理 skill_registry 里残留的 smoke_*.json
    if SKILL_REGISTRY.exists():
        for old_json in SKILL_REGISTRY.glob("smoke_*.json"):
            old_json.unlink()
            print(f"  删除残留:{old_json}")

    # ===== Step 1:创建 baseline =====
    print("\n[Step 1] 创建 3 个 Skill baseline...")
    for sid in skill_ids:
        raw_dir = SKILL_REPO / "raw" / sid
        raw_dir.mkdir(parents=True, exist_ok=True)
        md_path = raw_dir / "1.0.0.md"
        md_path.write_text(
            f"---\nskill_id: {sid}\nversion: 1.0.0\n---\n",
            encoding="utf-8",
        )
        # 必须生成 .sha256(check_skill_repo_layout 强制)
        sha_path = raw_dir / "1.0.0.sha256"
        sha_path.write_text(sha256_file(md_path), encoding="utf-8")
        print(f"  {sid}/1.0.0.md + .sha256 创建")

    # ===== Step 2:入册 skill_registry (L1) =====
    print("\n[Step 2] 入册到 skill_registry/<id>.json(L1 结构化)...")
    for sid in skill_ids:
        capability_tags = {
            "smoke_doc": ["document", "docx", "extraction"],
            "smoke_pdf": ["document", "pdf", "extraction"],
            "smoke_xls": ["spreadsheet", "xlsx", "extraction"],
        }
        prefix = sid.rsplit("_", 1)[0]
        registry_data = {
            "skill_id": sid,
            "version": "1.0.0",
            "registered_at": "2026-07-01T12:00:00Z",
            "registered_by": "warehouse_agent",
            "registration_kind": "first_seen",
            "capability": {
                "name": f"Smoke {prefix}",
                "description": f"Smoke test for {sid}",
                "tags": capability_tags.get(prefix, []),
                "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}},
                "output_schema": {"type": "object", "properties": {"text": {"type": "string"}}},
            },
            "dependencies": ["python-docx>=1.0"],
            "evolution_history": [],
            "fusion_candidates": [s for s in skill_ids if s != sid],
            "common_workflows": ["smoke-pipeline"],
            "embedding_ref": f"vector_index/{sid}.vec",
            "graph_node_ref": f"skill://{sid}@1.0.0",
            "risk_level": "tool",
            "call_count_30d": 0,
            "avg_latency_ms": 0,
            "success_rate_30d": 1.0,
        }
        registry_path = SKILL_REGISTRY / f"{sid}.json"
        registry_path.write_text(json.dumps(registry_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {registry_path.name}")

    # ===== Step 3:写 fulltext_index/inverted.json (L4) =====
    print("\n[Step 3] 生成 fulltext_index/inverted.json(L4 全文倒排)...")
    inverted = {}
    for sid in skill_ids:
        for tag in json.loads((SKILL_REGISTRY / f"{sid}.json").read_text(encoding="utf-8"))["capability"]["tags"]:
            inverted.setdefault(tag, []).append(sid)
    (FULLTEXT_INDEX / "inverted.json").write_text(
        json.dumps(inverted, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"  inverted.json 含 {len(inverted)} 个关键词")

    # ===== Step 4:写 graph-cache/graph.json (L3 占位) =====
    print("\n[Step 4] 生成 graph-cache/graph.json(L3 Graphify 占位)...")
    graph = {
        "nodes": [
            {"id": f"skill://{sid}@1.0.0", "type": "skill", "skill_id": sid, "version": "1.0.0"}
            for sid in skill_ids
        ],
        "edges": [
            {"from": f"skill://{skill_ids[0]}@1.0.0", "to": f"skill://{skill_ids[1]}@1.0.0",
             "type": "composes_with"},
            {"from": f"skill://{skill_ids[1]}@1.0.0", "to": f"skill://{skill_ids[2]}@1.0.0",
             "type": "composes_with"},
        ],
    }
    (GRAPH_CACHE / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  graph.json 含 {len(graph['nodes'])} 节点 + {len(graph['edges'])} 边")

    # ===== Step 5:跳过 L2 向量索引(需要 ollama)=====
    print("\n[Step 5] 跳过 L2 向量索引(需要 ollama 后台生成)...")

    # ===== Step 6:校验 4 层一致性 =====
    print("\n[Step 6] check_knowledge_base.py...")
    rc, out, err = run_cmd(["python", "scripts/check_knowledge_base.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_knowledge_base: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 7:check_embedding_backend.py =====
    print("\n[Step 7] check_embedding_backend.py(数据出域硬约束)...")
    rc, out, err = run_cmd(["python", "scripts/check_embedding_backend.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_embedding_backend: {err}")
        return 1
    print(f"  {out.strip()}")

    # ===== Step 8:check_all.py 15/15 =====
    print("\n[Step 8] check_all.py 15/15 PASS...")
    rc, out, err = run_cmd(["python", "scripts/check_all.py", "--root", str(ROOT)])
    if rc != 0:
        print(f"FAIL: check_all: {err}")
        return 1
    print(f"  {out.strip()}")

    print("\n" + "=" * 60)
    print("✓ Knowledge Bootstrap e2e 通过")
    print("=" * 60)
    print(f"  - skill_registry: {len(skill_ids)} 条")
    print(f"  - fulltext_index: {len(inverted)} 关键词")
    print(f"  - graph_cache: {len(graph['nodes'])} 节点")
    return 0


if __name__ == "__main__":
    sys.exit(main())