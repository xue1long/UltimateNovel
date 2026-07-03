"""Tests for ProjectLayout (Phase 1 W2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from memory_pkg import ProjectLayout


def test_layout_init_creates_all_dirs(tmp_path: Path):
    """init() creates the 5 canon category directories."""
    project_root = tmp_path / "new_project"
    ProjectLayout.init(project_root)

    for cat in ProjectLayout.CANON_CATEGORIES:
        cat_path = project_root / cat
        assert cat_path.exists()
        assert cat_path.is_dir()


def test_layout_init_is_idempotent(tmp_path: Path):
    """init() can be called multiple times without error."""
    project_root = tmp_path / "idem"
    ProjectLayout.init(project_root)
    ProjectLayout.init(project_root)  # Should not raise
    assert (project_root / "设定").exists()


def test_layout_state_path(tmp_path: Path):
    """state_path returns <root>/state.json."""
    project_root = tmp_path / "p"
    p = ProjectLayout.state_path(project_root)
    assert p == project_root / "state.json"


def test_layout_sqlite_path(tmp_path: Path):
    """sqlite_path returns <root>/memory.db."""
    project_root = tmp_path / "p"
    p = ProjectLayout.sqlite_path(project_root)
    assert p == project_root / "memory.db"


def test_layout_threads_json_path(tmp_path: Path):
    """threads_json_path returns <root>/追踪/threads.json."""
    project_root = tmp_path / "p"
    p = ProjectLayout.threads_json_path(project_root)
    assert p == project_root / "追踪" / "threads.json"


def test_layout_canon_paths(tmp_path: Path):
    """canon_paths returns a dict of 5 category -> path entries."""
    project_root = tmp_path / "p"
    paths = ProjectLayout.canon_paths(project_root)
    assert set(paths.keys()) == {"设定", "大纲", "正文", "对标", "追踪"}
    assert paths["设定"] == project_root / "设定"
    assert paths["正文"] == project_root / "正文"


def test_layout_vector_path_creates_dir(tmp_path: Path, monkeypatch):
    """vector_path returns ~/.novel-fusion/vectors/<id> and creates the dir."""
    # Patch home to a temp dir so we don't touch the real home
    fake_home = tmp_path / "fake_home"
    monkeypatch.setattr(Path, "home", lambda: fake_home)

    v_path = ProjectLayout.vector_path("my-project")
    expected = fake_home / ".novel-fusion" / "vectors" / "my-project"
    assert v_path == expected
    assert v_path.exists()
    assert v_path.is_dir()
