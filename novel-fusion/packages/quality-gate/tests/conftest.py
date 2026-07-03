"""Shared test fixtures for quality-gate tests."""

from pathlib import Path
import sys

# Ensure novel-fusion/scripts/ is importable for ai_tic_rules.
_scripts = Path(__file__).resolve().parents[3] / "scripts"
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
