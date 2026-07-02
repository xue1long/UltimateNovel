#!/usr/bin/env python3
"""Stub: inverted index (ADR-012 L4) - flat {keyword: [skill_ids]} format.

Reindexes:
  - skill_id (lowercased) -> [skill_id]
  - capability.tags (lowercased) -> [skill_id, ...]
  - capability.name tokens -> [skill_id, ...]
  - capability.description tokens -> [skill_id, ...]

Output schema matches scripts/check_knowledge_base.py:
    top-level dict, all keys str, all values list[str].
"""
import argparse
import json
import re
from pathlib import Path

_TOKEN = re.compile(r"[a-z0-9_\-一-鿿]{2,}", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text or "")]


def main():
    p = argparse.ArgumentParser(description="Rebuild fulltext inverted index (stub)")
    p.add_argument("--root", required=True)
    args = p.parse_args()
    root = Path(args.root).resolve()
    reg_dir = root / "skill_registry"
    idx_dir = root / "fulltext_index"
    idx_dir.mkdir(parents=True, exist_ok=True)
    inverted: dict[str, list[str]] = {}
    skill_count = 0
    for fp in sorted(reg_dir.glob("*.json")):
        try:
            rec = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        sid = rec.get("skill_id") or fp.stem
        skill_count += 1
        cap = rec.get("capability") or {}
        # index: skill_id itself
        inverted.setdefault(sid.lower(), []).append(sid)
        # index: tags
        for tag in cap.get("tags") or []:
            inverted.setdefault(str(tag).lower(), []).append(sid)
        # index: name tokens
        for tok in _tokens(cap.get("name", "")):
            inverted.setdefault(tok, []).append(sid)
        # index: description tokens
        for tok in _tokens(cap.get("description", "")):
            inverted.setdefault(tok, []).append(sid)
    # de-dup + sort for determinism
    inverted = {k: sorted(set(v)) for k, v in inverted.items()}
    inverted = dict(sorted(inverted.items()))
    out = idx_dir / "inverted.json"
    out.write_text(
        json.dumps(inverted, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"OK: wrote {out} (keywords={len(inverted)}, skills={skill_count})")


if __name__ == "__main__":
    main()
