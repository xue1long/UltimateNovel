"""Shared constants for the frontend e2e test package."""
from __future__ import annotations

from pathlib import Path

FRONTEND_ROOT = Path(__file__).resolve().parents[2]
DIST_DIR = FRONTEND_ROOT / "dist"

__all__ = ["FRONTEND_ROOT", "DIST_DIR"]