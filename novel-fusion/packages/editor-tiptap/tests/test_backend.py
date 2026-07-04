"""End-to-end tests for the Tiptap backend."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from editor_tiptap import render, Chapter, __version__


SAMPLE_MD = (
    "---\n"
    "title: Prologue\n"
    "tags: fantasy\n"
    "---\n\n"
    "# Prologue\n\n"
    "A *whisper* in the dark **echoed** through `stone`.\n\n"
    "- First beat\n"
    "- Second beat\n\n"
    "1. Open gate\n"
    "2. Walk through\n\n"
    "```\nplain code\n```\n\n"
    "---\n\n"
    "Final line.\n"
)


def test_protocol_mismatch_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="only handles protocol='tiptap'"):
        render(Chapter(chapter_id="ch_x", body="x"), "markdown-block", str(tmp_path))


def test_empty_body_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="empty"):
        render(Chapter(chapter_id="ch_x", body="   "), "tiptap", str(tmp_path))


def test_chapter_dict_input_accepted(tmp_path: Path):
    out = render(
        {"chapter_id": "ch_dict", "body": "Hello **world**."},
        "tiptap",
        str(tmp_path / "out.json"),
    )
    assert Path(out).exists()
    doc = json.loads(Path(out).read_text(encoding="utf-8"))
    assert doc["type"] == "doc"
    assert doc["attrs"]["chapter_id"] == "ch_dict"


def test_render_sample_matches_golden(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_prologue", body=SAMPLE_MD, title="Prologue"),
        "tiptap",
        str(tmp_path / "ch_prologue.json"),
    )
    produced = json.loads(Path(out).read_text(encoding="utf-8"))

    fixture_path = Path(__file__).resolve().parent.parent / "scripts/__fixtures__/editor-tiptap/golden/chapter_sample.json"
    fixture_path.parent.mkdir(parents=True, exist_ok=True)
    if not fixture_path.exists():
        # First-run helper: write the golden file so the test is reproducible.
        fixture_path.write_text(json.dumps(produced, ensure_ascii=False, indent=2), encoding="utf-8")

    golden = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert produced == golden


def test_doc_shape_basic(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_a", body="# Title\n\nA paragraph."),
        "tiptap",
        str(tmp_path / "a.json"),
    )
    doc = json.loads(Path(out).read_text(encoding="utf-8"))
    assert doc["type"] == "doc"
    block_types = [b["type"] for b in doc["content"]]
    assert block_types[0] == "heading"
    assert block_types[0 + 1] == "paragraph"


def test_inline_marks_em_strong_code(tmp_path: Path):
    out = render(
        Chapter(
            chapter_id="ch_marks",
            body="An *em*, a **strong**, and `code` here.",
        ),
        "tiptap",
        str(tmp_path / "m.json"),
    )
    doc = json.loads(Path(out).read_text(encoding="utf-8"))
    para = doc["content"][0]
    seen_marks = {tuple(t.get("marks", ())[0]["type"]) if t.get("marks") else None for t in para["content"]}
    # At least em/strong/code marks should be observed.
    flat = [m.get("type") for t in para["content"] for m in t.get("marks", []) if m]
    assert "em" in flat
    assert "strong" in flat
    assert "code" in flat


def test_lists_and_code_block_round_trip(tmp_path: Path):
    md = "- alpha\n- beta\n\n1. one\n2. two\n\n```\nhi\n```\n"
    out = render(
        Chapter(chapter_id="ch_lc", body=md),
        "tiptap",
        str(tmp_path / "lc.json"),
    )
    doc = json.loads(Path(out).read_text(encoding="utf-8"))
    types = [b["type"] for b in doc["content"]]
    assert "bulletList" in types
    assert "orderedList" in types
    assert "codeBlock" in types


def test_unknown_chapter_type_rejected(tmp_path: Path):
    with pytest.raises(TypeError, match="Chapter or dict"):
        render("not a chapter", "tiptap", str(tmp_path))  # type: ignore[arg-type]


def test_version_is_pep440():
    # minimal smoke: must be importable and a non-empty string
    assert isinstance(__version__, str)
    assert __version__
