"""Tests for VectorStore (Phase 1 W2 — JSON fallback)."""
from __future__ import annotations

from pathlib import Path

import pytest

from memory_pkg import VectorStore


def test_vector_add_and_count(tmp_path: Path):
    """add() increments count, delete() decrements."""
    store_path = tmp_path / "vectors"
    vs = VectorStore(store_path)

    assert vs.count() == 0
    vs.add("ch_001", "Some text about Eldoria.", {"lang": "zh"})
    vs.add("ch_002", "Another chapter about a hidden sword.", {"lang": "zh"})
    assert vs.count() == 2

    deleted = vs.delete("ch_001")
    assert deleted is True
    assert vs.count() == 1


def test_vector_delete_nonexistent(tmp_path: Path):
    """delete() returns False when id doesn't exist."""
    vs = VectorStore(tmp_path / "vectors")
    assert vs.delete("missing") is False


def test_vector_search_substring_match(tmp_path: Path):
    """search() finds documents containing the query substring."""
    vs = VectorStore(tmp_path / "vectors")
    vs.add("ch_001", "The kingdom of Eldoria was ruled by a wise queen.")
    vs.add("ch_002", "A traveling merchant arrived at the gates of Eldoria.")
    vs.add("ch_003", "Completely unrelated content about magic swords.")

    results = vs.search("Eldoria", top_k=5)
    assert len(results) == 2
    ids = {r["id"] for r in results}
    assert ids == {"ch_001", "ch_002"}


def test_vector_search_top_k_limit(tmp_path: Path):
    """search() respects top_k parameter."""
    vs = VectorStore(tmp_path / "vectors")
    for i in range(10):
        vs.add(f"ch_{i:03d}", f"Document about magic item {i}.")
    results = vs.search("magic", top_k=3)
    assert len(results) == 3


def test_vector_search_no_results(tmp_path: Path):
    """search() returns empty list when nothing matches."""
    vs = VectorStore(tmp_path / "vectors")
    vs.add("ch_001", "Hello world")
    results = vs.search("xyz_no_match")
    assert results == []


def test_vector_search_empty_query(tmp_path: Path):
    """search() with empty query returns empty list."""
    vs = VectorStore(tmp_path / "vectors")
    vs.add("ch_001", "text")
    assert vs.search("") == []


def test_vector_clear(tmp_path: Path):
    """clear() removes all documents."""
    vs = VectorStore(tmp_path / "vectors")
    vs.add("a", "alpha")
    vs.add("b", "bravo")
    assert vs.count() == 2
    vs.clear()
    assert vs.count() == 0


def test_vector_persistence(tmp_path: Path):
    """Data persists across VectorStore instances."""
    store_path = tmp_path / "vectors"
    vs1 = VectorStore(store_path)
    vs1.add("ch_x", "persistent content")

    vs2 = VectorStore(store_path)
    assert vs2.count() == 1
    results = vs2.search("persistent")
    assert len(results) == 1


def test_vector_metadata_preserved(tmp_path: Path):
    """Metadata is stored and returned in search results."""
    vs = VectorStore(tmp_path / "vectors")
    vs.add("ch_001", "text", metadata={"kind": "chapter", "version": 1})
    results = vs.search("text")
    assert results[0]["metadata"] == {"kind": "chapter", "version": 1}
