#!/usr/bin/env python3
"""Phase 4 W6 — core_body byte-diff audit (ADR-0022 §7 R3 / §9 #6).

Verifies the PyInstaller single binary does NOT contain any reference
to the skill-evolution-studio runtime (the ``core_body``).

Why this matters:
    novel-fusion is a **sibling skill** to skill-evolution-studio.
    The PyInstaller binary is shipped to end users.  If the build
    accidentally drags in the parent repo's runtime modules, every
    user receives a copy of the LLM-judge / executor / monitor /
    auditor logic — leaking the "core_body" into the wild.

Usage:
    python scripts/audit_core_body.py \\
        --exe novel-fusion/packages/web-monolith/dist/pyi/novel-fusion.exe

Exit code 0 on CLEAN, non-zero on HIT.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Patterns whose presence in the binary indicates a leak.
# Keep this list short — every entry should be a binary-EXACT match
# so a false positive (e.g. a chat-message string containing
# "skill_evolution") is impossible.
SUSPICIOUS_PATTERNS: tuple[bytes, ...] = (
    b"skill_evolution_studio",
    b"skill_evolution_executor",
    b"skill_evolution_judge",
    b"skill_evolution_monitor",
    b"skill_evolution_analyzer",
    b"skill_evolution_auditor",
    b"skill_evolution_orchestrator",
    b"skill_evolution_fusion",
    b"skill_evolution_refine",
    b"skill_evolution_workflow",
    b"skill_evolution_clarifier",
    b"skill_evolution_skillsmith",
    b"skill_evolution_trainer",
    b"skill_evolution_novel_fusion",
    # The literal core_body hash table — checked in ADR-001 §3
    # (single-rule-source doctrine) and ADR-0022 §7 R3.
    b"core_body",
    # Parent-repo script paths that must not appear in a user binary.
    b"scripts/check_all.py",
    b"scripts/check_rules_json.py",
    b"scripts/check_state_machine_legality.py",
)


def audit(exe_path: Path) -> int:
    if not exe_path.is_file():
        print(f"ERROR: {exe_path} is not a file", file=sys.stderr)
        return 2
    data = exe_path.read_bytes()
    print(f"Auditing {exe_path}")
    print(f"  size: {len(data):,} bytes ({len(data) / 1024 / 1024:.2f} MB)")
    print()
    hits = 0
    for pattern in SUSPICIOUS_PATTERNS:
        count = data.count(pattern)
        status = "CLEAN" if count == 0 else f"HIT x{count}"
        print(f"  {pattern.decode('utf-8', errors='replace'):50s}  {status}")
        if count > 0:
            hits += 1
    print()
    if hits == 0:
        print("OK: no core_body leaks detected")
        return 0
    print(f"FAIL: {hits} core_body pattern(s) found in {exe_path}", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True,
                        help="Path to the PyInstaller-built binary")
    args = parser.parse_args()
    return audit(args.exe)


if __name__ == "__main__":
    raise SystemExit(main())