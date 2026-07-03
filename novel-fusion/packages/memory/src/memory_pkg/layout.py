"""L2 five-tier memory — Project directory layout (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- Project directory layout convention
- Path helpers for state.json / memory.db / canon dirs / vector store
- All static methods for use as a stateless layout module
"""
from __future__ import annotations

import os
from pathlib import Path

__version__ = "0.2.0"


# Vector store location: ~/.novel-fusion/vectors/<project_id>/
def _default_vector_root() -> Path:
    """Get the default vector store root (~/.novel-fusion/vectors/)."""
    return Path.home() / ".novel-fusion" / "vectors"


class ProjectLayout:
    """Project directory layout convention.

    Convention:
        <project_root>/
        ├── state.json         # 1. JSON State
        ├── memory.db          # 2. SQLite TS
        ├── 设定/              # 3. Markdown Canon
        ├── 大纲/
        ├── 正文/
        ├── 对标/
        └── 追踪/
        # 4. Vector store at ~/.novel-fusion/vectors/<project_id>/

    All methods are static — layout is a stateless convention module.
    """

    CANON_CATEGORIES: tuple[str, ...] = ("设定", "大纲", "正文", "对标", "追踪")

    @staticmethod
    def init(project_root: Path) -> None:
        """Create the project directory structure.

        mkdir -p the 5 canon category directories. Does NOT create
        state.json or memory.db (those are created lazily by their stores).

        Args:
            project_root: Path to the project root
        """
        root = Path(project_root)
        root.mkdir(parents=True, exist_ok=True)
        for cat in ProjectLayout.CANON_CATEGORIES:
            (root / cat).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def state_path(project_root: Path) -> Path:
        """Path to the JSON state file."""
        return Path(project_root) / "state.json"

    @staticmethod
    def sqlite_path(project_root: Path) -> Path:
        """Path to the SQLite time-series database."""
        return Path(project_root) / "memory.db"

    @staticmethod
    def threads_json_path(project_root: Path) -> Path:
        """Path to the Foreshadow Ledger threads.json (under 追踪/)."""
        return Path(project_root) / "追踪" / "threads.json"

    @staticmethod
    def canon_paths(project_root: Path) -> dict[str, Path]:
        """Map of category name -> directory path for the 5 canon categories.

        Returns:
            dict[str, Path]: e.g. {'设定': Path('.../设定'), '大纲': Path('.../大纲'), ...}
        """
        root = Path(project_root)
        return {cat: root / cat for cat in ProjectLayout.CANON_CATEGORIES}

    @staticmethod
    def vector_path(project_id: str) -> Path:
        """Path to the vector store for a given project.

        Located at ~/.novel-fusion/vectors/<project_id>/

        Args:
            project_id: Unique project identifier

        Returns:
            Path: The vector store directory path
        """
        path = _default_vector_root() / project_id
        path.mkdir(parents=True, exist_ok=True)
        return path
