#!/usr/bin/env python3
"""Stub: emit a 32-dim placeholder vector hashed from skill_registry/<id>.json."""
import argparse
import hashlib
import json
from pathlib import Path

ALLOWED_BACKENDS = ("ollama", "claude-cli")
DIM = 32

def main():
    p = argparse.ArgumentParser(description="Rebuild embedding (stub 32-dim)")
    p.add_argument("--skill-id", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--backend", required=True, choices=ALLOWED_BACKENDS)
    args = p.parse_args()
    root = Path(args.root).resolve()
    src = root / "skill_registry" / f"{args.skill_id}.json"
    if not src.exists():
        raise SystemExit(f"missing registry: {src}")
    payload = src.read_text(encoding="utf-8").encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    # expand sha256 (32 bytes) -> 32 dims normalised in [-1,1]
    vec = [(b - 127.5) / 127.5 for b in digest]
    out_dir = root / "vector_index"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{args.skill_id}.vec"
    out.write_text(json.dumps({
        "skill_id": args.skill_id,
        "backend": args.backend,
        "dim": DIM,
        "vector": vec,
    }), encoding="utf-8")
    print(f"OK: wrote {out} (backend={args.backend}, dim={DIM})")

if __name__ == "__main__":
    main()
