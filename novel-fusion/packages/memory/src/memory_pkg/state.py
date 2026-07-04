"""L2 five-tier memory state — JSON State 读写 + atomic write (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- Backed by a single JSON file per project
- Atomic write via tempfile + rename
- Auto-backup to .bak on every write (configurable)
- restore_from_backup() for recovery from corruption
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

__version__ = "1.0.0"


class JSONState:
    """JSON State 读写 + atomic write.

    Backed by a single JSON file per project. Atomic write via tempfile + rename.
    Auto-backup to .bak on every write (configurable).

    Attributes:
        path: Path to the JSON file
        backup: Whether to create a .bak file on every successful write
    """

    def __init__(self, path: Path, backup: bool = True) -> None:
        self.path = Path(path)
        self.backup = backup
        # Ensure parent dir exists; cheap idempotent
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            # Initialize empty state file
            self.write({})

    def read(self) -> dict[str, Any]:
        """Read the current state from disk.

        Returns:
            dict[str, Any]: The state dictionary. Empty dict if file doesn't exist.

        Raises:
            json.JSONDecodeError: If the file is corrupted.
        """
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            # Schema violation - return empty dict
            return {}
        return data

    def write(self, data: dict[str, Any]) -> None:
        """Atomically write data to disk.

        Uses tempfile + rename for atomicity. If backup is True,
        copies the current file to <path>.bak before overwriting.

        Args:
            data: Dictionary to write as JSON
        """
        if not isinstance(data, dict):
            raise TypeError(f"data must be dict, got {type(data).__name__}")

        # Backup current file if it exists and backup is enabled
        if self.backup and self.path.exists():
            backup_path = self.path.with_suffix(self.path.suffix + ".bak")
            try:
                shutil.copy2(self.path, backup_path)
            except OSError:
                # Backup failure shouldn't block write
                pass

        # Atomic write: write to temp file, fsync, rename
        dir_path = self.path.parent
        dir_path.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=str(dir_path),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    # fsync may not be supported on all filesystems
                    pass
            # Atomic rename
            os.replace(tmp_path, self.path)
        except Exception:
            # Clean up temp file on failure
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def update(self, **kwargs: Any) -> None:
        """Update the state with the given keyword arguments.

        Reads current state, merges kwargs, writes atomically.

        Args:
            **kwargs: Key-value pairs to merge into the state
        """
        current = self.read()
        current.update(kwargs)
        self.write(current)

    def restore_from_backup(self) -> bool:
        """Restore the state from the .bak file.

        Returns:
            bool: True if backup was found and restored, False if no backup exists.

        Raises:
            json.JSONDecodeError: If the backup file is also corrupted.
        """
        backup_path = self.path.with_suffix(self.path.suffix + ".bak")
        if not backup_path.exists():
            return False

        # Read backup, write to main file atomically
        with backup_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self.write(data)
        return True
