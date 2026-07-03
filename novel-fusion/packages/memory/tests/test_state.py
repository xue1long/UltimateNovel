"""Tests for JSONState (Phase 1 W2)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from memory_pkg import JSONState


def test_state_initializes_empty_file(tmp_path: Path):
    """JSONState initializes the file with an empty dict if it doesn't exist."""
    path = tmp_path / "state.json"
    assert not path.exists()
    state = JSONState(path)
    assert path.exists()
    assert state.read() == {}


def test_state_write_creates_backup(tmp_path: Path):
    """Each successful write creates a .bak file with the previous contents."""
    path = tmp_path / "state.json"
    state = JSONState(path, backup=True)

    state.write({"version": 1, "title": "first"})
    # First write creates a backup that may be empty (no previous file)
    # but the second write should definitely create one with v1 contents.
    state.write({"version": 2, "title": "second"})

    bak_path = path.with_suffix(path.suffix + ".bak")
    assert bak_path.exists()
    backup_data = json.loads(bak_path.read_text(encoding="utf-8"))
    assert backup_data == {"version": 1, "title": "first"}


def test_state_atomic_write_creates_backup(tmp_path: Path):
    """The state file is updated, and the previous version is in .bak."""
    path = tmp_path / "state.json"
    state = JSONState(path, backup=True)

    state.write({"chapters": ["ch_001"]})
    state.write({"chapters": ["ch_001", "ch_002"]})

    # Main file has latest
    current = state.read()
    assert current == {"chapters": ["ch_001", "ch_002"]}

    # Backup has previous
    bak = path.with_suffix(path.suffix + ".bak")
    backup_data = json.loads(bak.read_text(encoding="utf-8"))
    assert backup_data == {"chapters": ["ch_001"]}


def test_state_no_backup_when_disabled(tmp_path: Path):
    """If backup=False, no .bak file is created."""
    path = tmp_path / "state.json"
    state = JSONState(path, backup=False)
    state.write({"a": 1})
    state.write({"a": 2})

    bak = path.with_suffix(path.suffix + ".bak")
    assert not bak.exists()


def test_state_update_merges_kwargs(tmp_path: Path):
    """update() merges kwargs into the current state."""
    path = tmp_path / "state.json"
    state = JSONState(path)
    state.write({"a": 1, "b": 2})
    state.update(b=99, c=3)
    assert state.read() == {"a": 1, "b": 99, "c": 3}


def test_state_restore_from_backup(tmp_path: Path):
    """restore_from_backup() restores the .bak contents to the main file."""
    path = tmp_path / "state.json"
    state = JSONState(path, backup=True)

    state.write({"version": "old"})
    state.write({"version": "new"})

    # Sanity: main is "new", backup is "old"
    assert state.read() == {"version": "new"}

    # Restore
    restored = state.restore_from_backup()
    assert restored is True
    assert state.read() == {"version": "old"}


def test_state_restore_from_backup_no_backup(tmp_path: Path):
    """restore_from_backup() returns False when no .bak exists."""
    path = tmp_path / "state.json"
    state = JSONState(path, backup=False)
    state.write({"a": 1})
    assert state.restore_from_backup() is False


def test_state_atomic_write_does_not_corrupt_on_failure(tmp_path: Path, monkeypatch):
    """If json.dump fails mid-write, the original file should remain intact."""
    import os

    path = tmp_path / "state.json"
    state = JSONState(path, backup=True)
    state.write({"original": True})

    # Force json.dump to fail
    import memory_pkg.state as state_mod
    original_dump = state_mod.json.dump
    def failing_dump(*args, **kwargs):
        raise RuntimeError("simulated disk full")
    monkeypatch.setattr(state_mod.json, "dump", failing_dump)

    with pytest.raises(RuntimeError):
        state.write({"original": False, "extra": "data"})

    # The original file should still be intact (atomic write preserved it)
    assert state.read() == {"original": True}


def test_state_write_rejects_non_dict(tmp_path: Path):
    """write() raises TypeError if data is not a dict."""
    path = tmp_path / "state.json"
    state = JSONState(path)
    with pytest.raises(TypeError):
        state.write("not a dict")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        state.write([1, 2, 3])  # type: ignore[arg-type]
