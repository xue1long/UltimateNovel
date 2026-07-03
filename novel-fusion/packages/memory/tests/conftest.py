"""Shared test fixtures for memory_pkg tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure the src/ directory is on sys.path so tests can import memory_pkg
SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


@pytest.fixture
def tmp_project_root(tmp_path: Path) -> Path:
    """A temporary project root with the 5 canon directories pre-created."""
    project_root = tmp_path / "novel_project"
    project_root.mkdir()
    for cat in ("设定", "大纲", "正文", "对标", "追踪"):
        (project_root / cat).mkdir()
    return project_root
