#!/usr/bin/env python3
"""Stub: rebuild complete graph from skill_registry/*.json -> graph-cache/graph.json."""
import argparse
import itertools
import json
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description="Rebuild graph (stub, complete)")
    p.add_argument("--root", required=True)
    args = p.parse_args()
    root = Path(args.root).resolve()
    reg_dir = root / "skill_registry"
    cache_dir = root / "graph-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    nodes = []
    for fp in sorted(reg_dir.glob("*.json")):
        try:
            rec = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        nodes.append({
            "id": rec.get("skill_id") or fp.stem,
            "version": rec.get("version"),
            "risk_level": rec.get("risk_level"),
        })
    edges = [{"src": a["id"], "dst": b["id"], "kind": "stub"}
             for a, b in itertools.combinations(nodes, 2)]
    graph = {"nodes": nodes, "edges": edges, "schema": "complete-stub-v1"}
    out = cache_dir / "graph.json"
    out.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: wrote {out} (nodes={len(nodes)}, edges={len(edges)})")

if __name__ == "__main__":
    main()
