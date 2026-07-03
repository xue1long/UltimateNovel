import tempfile
from pathlib import Path

from editor_md.backend import MarkdownEditor, EditorFile, FileKind


def test_read_missing_file_returns_empty():
    with tempfile.TemporaryDirectory() as td:
        editor = MarkdownEditor(Path(td))
        f = editor.read(FileKind.CHAPTER, "ch_999")
        assert f.kind == FileKind.CHAPTER
        assert f.name == "ch_999"
        assert f.frontmatter == {}
        assert f.body == ""


def test_write_and_read_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        editor = MarkdownEditor(Path(td))
        original = EditorFile(
            kind=FileKind.SETTING,
            name="world",
            frontmatter={"title": "World 1", "tags": "fantasy"},
            body="## Overview\n\nThe world of magic.",
            path="设定/world.md",
        )
        editor.write(original)
        loaded = editor.read(FileKind.SETTING, "world")
        assert loaded.kind == original.kind
        assert loaded.name == original.name
        assert loaded.frontmatter == original.frontmatter
        assert loaded.body == original.body


def test_list_chapters_sorted():
    with tempfile.TemporaryDirectory() as td:
        editor = MarkdownEditor(Path(td))
        # Create chapter files in unsorted order
        chapters_dir = editor.root / "正文" / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        (chapters_dir / "ch_010.md").write_text("# Ch10", encoding="utf-8")
        (chapters_dir / "ch_003.md").write_text("# Ch3", encoding="utf-8")
        (chapters_dir / "ch_025.md").write_text("# Ch25", encoding="utf-8")

        names = editor.list_chapters()
        assert len(names) == 3
        assert names == ["ch_003", "ch_010", "ch_025"]


def test_list_files_by_kind():
    with tempfile.TemporaryDirectory() as td:
        editor = MarkdownEditor(Path(td))
        setting_dir = editor.root / "设定"
        setting_dir.mkdir(parents=True, exist_ok=True)
        (setting_dir / "world.md").write_text("# World", encoding="utf-8")
        (setting_dir / "characters.md").write_text("# Characters", encoding="utf-8")

        names = editor.list_files(FileKind.SETTING)
        assert len(names) == 2
        assert "characters" in names
        assert "world" in names


def test_parse_frontmatter_basic():
    text = "---\ntitle: My World\ntags: fantasy\n---\n\n# Body\nSome content."
    fm, body = MarkdownEditor._parse_frontmatter(text)
    assert fm == {"title": "My World", "tags": "fantasy"}
    assert body == "# Body\nSome content."


def test_parse_frontmatter_no_frontmatter():
    text = "# Just a heading\n\nNo frontmatter here."
    fm, body = MarkdownEditor._parse_frontmatter(text)
    assert fm == {}
    assert body == "# Just a heading\n\nNo frontmatter here."


def test_init_creates_kind_directories():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # Ensure directories don't exist yet
        for kind in FileKind:
            assert not (root / kind.value).exists()

        MarkdownEditor(root)
        for kind in FileKind:
            assert (root / kind.value).is_dir()


def test_write_updates_existing_file():
    with tempfile.TemporaryDirectory() as td:
        editor = MarkdownEditor(Path(td))
        f1 = EditorFile(
            kind=FileKind.OUTLINE,
            name="plot",
            frontmatter={"version": "1"},
            body="Original outline.",
            path="大纲/plot.md",
        )
        editor.write(f1)

        f2 = EditorFile(
            kind=FileKind.OUTLINE,
            name="plot",
            frontmatter={"version": "2", "author": "me"},
            body="Updated outline.",
            path="大纲/plot.md",
        )
        editor.write(f2)

        reloaded = editor.read(FileKind.OUTLINE, "plot")
        assert reloaded.frontmatter == {"version": "2", "author": "me"}
        assert reloaded.body == "Updated outline."
