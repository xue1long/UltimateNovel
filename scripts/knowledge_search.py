#!/usr/bin/env python3
"""Stub: in-memory grep over skill_registry by capability.tags + skill_id."""
import argparse
import json
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description="Search skill_registry (stub)")
    p.add_argument("--query", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--kind", default="tag")
    args = p.parse_args()
    root = Path(args.root).resolve()
    reg_dir = root / "skill_registry"
    if not reg_dir.exists():
        print("[]")
        return
    q = args.query.lower()
    hits = []
    for fp in reg_dir.glob("*.json"):
        try:
            rec = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        sid = (rec.get("skill_id") or fp.stem).lower()
        tags = [str(t).lower() for t in (rec.get("capability", {}) or {}).get("tags", [])]
        match = (q in sid) if args.kind == "skill_id" else (q in " ".join(tags))
        if match:
            hits.append(rec.get("skill_id") or fp.stem)
    print(json.dumps(sorted(set(hits)), ensure_ascii=False))

if __name__ == "__main__":
    main()
