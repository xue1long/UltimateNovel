#!/usr/bin/env python3
"""Stub: register a skill into skill_registry/<id>.json (FIX-PLAN V1.1.1 §1.1)."""
import argparse
import json
import datetime as dt
from pathlib import Path

REQUIRED_FIELDS = (
    "skill_id", "version", "registered_at", "registered_by",
    "registration_kind", "capability", "dependencies",
    "evolution_history", "fusion_candidates", "common_workflows",
    "embedding_ref", "graph_node_ref", "risk_level",
    "call_count_30d", "avg_latency_ms", "success_rate_30d",
)

def main():
    p = argparse.ArgumentParser(description="Register skill into skill_registry")
    p.add_argument("--skill-id", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--capability", required=True, help="JSON string")
    p.add_argument("--dependencies", nargs="*", default=[])
    p.add_argument("--risk-level", default="low")
    p.add_argument("--registered-by", default="dev")
    args = p.parse_args()
    root = Path(args.root).resolve()
    reg_dir = root / "skill_registry"
    reg_dir.mkdir(parents=True, exist_ok=True)
    cap = json.loads(args.capability)
    record = {f: None for f in REQUIRED_FIELDS}
    record["skill_id"] = args.skill_id
    record["version"] = "0.1.0"
    record["registered_at"] = dt.datetime.utcnow().isoformat() + "Z"
    record["registered_by"] = args.registered_by
    record["registration_kind"] = "stub"
    record["capability"] = cap
    record["dependencies"] = list(args.dependencies)
    record["evolution_history"] = []
    record["fusion_candidates"] = []
    record["common_workflows"] = []
    record["embedding_ref"] = None
    record["graph_node_ref"] = None
    record["risk_level"] = args.risk_level
    record["call_count_30d"] = 0
    record["avg_latency_ms"] = 0.0
    record["success_rate_30d"] = 1.0
    out = reg_dir / f"{args.skill_id}.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: registered {args.skill_id} -> {out}")

if __name__ == "__main__":
    main()
