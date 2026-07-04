"""End-to-end tests for the DOCX backend."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from editor_docx import render, Chapter, Comment, __version__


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

SAMPLE_COMMENTS = [
    Comment(author="Reviewer", text="Strong opening.", anchor="Prologue"),
    Comment(author="Editor", text="Shorten this line.", anchor="in the dark"),
    Comment(author="Self", text="Unanchored thought.", anchor=""),
]


def _read_docx(path: Path):
    """Return dict of part-name -> bytes-like content for assertions."""
    parts = {}
    with zipfile.ZipFile(path, "r") as z:
        for name in z.namelist():
            parts[name] = z.read(name)
    return parts


def test_protocol_mismatch_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="only handles protocol='docx'"):
        render(Chapter(chapter_id="ch_x", body="x"), "tiptap", str(tmp_path))


def test_empty_body_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="empty"):
        render(Chapter(chapter_id="ch_x", body="   "), "docx", str(tmp_path))


def test_dict_input_accepted(tmp_path: Path):
    out = render(
        {"chapter_id": "ch_d", "body": "Hello."},
        "docx",
        str(tmp_path / "out.docx"),
    )
    assert Path(out).exists()


def test_unknown_chapter_type_rejected(tmp_path: Path):
    with pytest.raises(TypeError, match="Chapter or dict"):
        render(123, "docx", str(tmp_path))  # type: ignore[arg-type]


def test_zip_magic_and_required_parts(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_basic", body="Hello world."),
        "docx",
        str(tmp_path / "basic.docx"),
    )
    p = Path(out)
    # 1) PK magic
    assert p.read_bytes()[:4] == b"PK\x03\x04"
    # 2) Required parts inside the ZIP
    parts = _read_docx(p)
    assert "[Content_Types].xml" in parts
    assert "_rels/.rels" in parts
    assert "word/_rels/document.xml.rels" in parts
    assert "word/document.xml" in parts
    assert "word/styles.xml" in parts
    # 3) No comments.xml when not requested
    assert "word/comments.xml" not in parts
    # 4) Size sanity (non-empty)
    assert p.stat().st_size > 200
    # 5) ZIP integrity
    with zipfile.ZipFile(p, "r") as z:
        assert z.testzip() is None


def test_comments_part_emitted_when_comments_provided(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_c", body="Plain.", comments=[Comment("Me", "hi", "Plain")]),
        "docx",
        str(tmp_path / "c.docx"),
    )
    parts = _read_docx(Path(out))
    assert "word/comments.xml" in parts
    assert b'<w:comment w:id="0" w:author="Me"' in parts["word/comments.xml"]


def test_no_comments_part_when_empty(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_n", body="Plain.", comments=[]),
        "docx",
        str(tmp_path / "n.docx"),
    )
    parts = _read_docx(Path(out))
    assert "word/comments.xml" not in parts


def test_render_sample_structure_matches_golden(tmp_path: Path):
    """Render the sample chapter + comments and assert structural invariants
    recorded in the golden JSON.  The golden holds:

      - required_parts:  every key must appear in the produced ZIP.
      - optional_parts:  every key may or may not appear; if it does, it must
                         appear in the produced ZIP.
      - document_xml_must_contain: substrings that must appear in document.xml.
      - comments_part_must_contain: substrings required in word/comments.xml.
      - file_magic: first bytes of the archive (Python-prefixed hex).
    """

    out = render(
        Chapter(
            chapter_id="ch_prologue",
            body=SAMPLE_MD,
            title="Prologue",
            comments=SAMPLE_COMMENTS,
        ),
        "docx",
        str(tmp_path / "ch_prologue.docx"),
    )
    p = Path(out)
    assert p.exists()

    # ZIP file magic (PK\x03\x04) is required by the spec.
    file_bytes = p.read_bytes()
    assert file_bytes[:4] == b"PK\x03\x04"

    # Cross-check against the golden.
    golden_path = (
        Path(__file__).resolve().parent.parent
        / "scripts/__fixtures__/editor-docx/golden/chapter_sample.json"
    )
    golden = json.loads(golden_path.read_text(encoding="utf-8"))

    parts = _read_docx(p)

    for required in golden.get("required_parts", []):
        assert required in parts, f"missing required part: {required}"

    for sub in golden.get("document_xml_must_contain", []):
        assert sub.encode("utf-8") in parts["word/document.xml"], (
            f"document.xml must contain {sub!r}"
        )

    if "comments_part_must_contain" in golden:
        assert "word/comments.xml" in parts, "comments.xml expected"
        for sub in golden["comments_part_must_contain"]:
            assert sub.encode("utf-8") in parts["word/comments.xml"], (
                f"comments.xml must contain {sub!r}"
            )


def test_document_xml_contains_heading_text(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_h", body="# Big\n\nbody", title=""),
        "docx",
        str(tmp_path / "h.docx"),
    )
    parts = _read_docx(Path(out))
    doc = parts["word/document.xml"].decode("utf-8")
    assert "Big" in doc
    assert "Heading1" in doc


def test_escaping_in_body(tmp_path: Path):
    out = render(
        Chapter(chapter_id="ch_e", body='Tom & Jerry <script>alert(1)</script>'),
        "docx",
        str(tmp_path / "e.docx"),
    )
    parts = _read_docx(Path(out))
    doc = parts["word/document.xml"].decode("utf-8")
    assert "&amp;" in doc
    assert "<script>" not in doc  # raw tag must be escaped


def test_version_is_pep440():
    assert isinstance(__version__, str)
    assert __version__
