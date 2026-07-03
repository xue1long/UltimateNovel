"""Tests for MarkdownCanon (Phase 1 W2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from memory_pkg import MarkdownCanon


@pytest.fixture
def canon(tmp_project_root: Path) -> MarkdownCanon:
    return MarkdownCanon(tmp_project_root)


def test_canon_list_files_empty(canon: MarkdownCanon):
    """Empty category returns empty list."""
    assert canon.list_files("设定") == []
    assert canon.list_names("设定") == []


def test_canon_write_and_read(canon: MarkdownCanon, tmp_project_root: Path):
    """write() then read() returns the same frontmatter and body."""
    canon.write(
        "设定",
        "world.md",
        frontmatter={"title": "World Bible", "version": 1, "tags": ["fantasy", "magic"]},
        body="# World\n\nThe realm of Eldoria...",
    )

    fm, body = canon.read("设定", "world.md")
    assert fm["title"] == "World Bible"
    assert fm["version"] == 1
    assert fm["tags"] == ["fantasy", "magic"]
    assert "The realm of Eldoria" in body


def test_canon_list_files_after_write(canon: MarkdownCanon):
    """After writing files, list_files returns them."""
    canon.write("设定", "world.md", frontmatter={}, body="w")
    canon.write("设定", "characters.md", frontmatter={}, body="c")
    canon.write("大纲", "outline.md", frontmatter={}, body="o")

    setting_files = canon.list_names("设定")
    assert "world.md" in setting_files
    assert "characters.md" in setting_files
    assert len(setting_files) == 2

    outline_files = canon.list_names("大纲")
    assert outline_files == ["outline.md"]


def test_canon_recursive_file_listing(canon: MarkdownCanon):
    """Recursive listing under 正文/chapters/ works."""
    canon.write("正文", "chapters/ch_001.md", frontmatter={"id": "ch_001"}, body="c1")
    canon.write("正文", "chapters/ch_002.md", frontmatter={"id": "ch_002"}, body="c2")
    files = canon.list_names("正文")
    assert "chapters/ch_001.md" in files
    assert "chapters/ch_002.md" in files


def test_canon_read_nonexistent_raises(canon: MarkdownCanon):
    """Reading a non-existent file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        canon.read("设定", "missing.md")


def test_canon_rejects_unknown_category(canon: MarkdownCanon):
    """Unknown category raises ValueError."""
    with pytest.raises(ValueError, match="Unknown category"):
        canon.list_files("not_a_category")
    with pytest.raises(ValueError, match="Unknown category"):
        canon.write("not_a_category", "x.md", body="")


def test_canon_creates_parent_dirs(canon: MarkdownCanon, tmp_project_root: Path):
    """write() creates intermediate directories as needed."""
    canon.write("正文", "chapters/arc1/ch_010.md", body="arc 1 ch 10")
    assert (tmp_project_root / "正文" / "chapters" / "arc1" / "ch_010.md").exists()
    fm, body = canon.read("正文", "chapters/arc1/ch_010.md")
    assert "arc 1 ch 10" in body


def test_canon_overwrites_existing(canon: MarkdownCanon):
    """write() overwrites existing file content."""
    canon.write("设定", "world.md", frontmatter={"version": 1}, body="v1 body")
    canon.write("设定", "world.md", frontmatter={"version": 2}, body="v2 body")

    fm, body = canon.read("设定", "world.md")
    assert fm["version"] == 2
    assert body == "v2 body"
