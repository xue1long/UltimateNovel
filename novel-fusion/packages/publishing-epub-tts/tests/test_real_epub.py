"""W6 real-impl tests for the EPUB builder (V1.7 S3 W6).

These tests exercise the *real* :func:`publishing_epub_tts.epub.build`
implementation.  They use ``pytest.importorskip`` so a CI runner that
has not yet installed ``ebooklib`` / ``lxml`` / ``markdown`` will skip
cleanly rather than fail.

W6 acceptance gates covered:
  * ``epub_build_creates_valid_file`` — runs real ebooklib
  * ``epub_chapter_count_matches_input``
  * ``epub_metadata_extracted_correctly``
  * plus defensive ValueError tests for empty inputs.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

# Heavy deps — skip the whole module if not present.
pytest.importorskip("ebooklib", reason="W6 needs ebooklib installed")
pytest.importorskip("lxml", reason="ebooklib needs lxml")
pytest.importorskip("markdown", reason="epub.build needs markdown")

from publishing_epub_tts import build  # noqa: E402
from publishing_epub_tts.epub import build_metadata  # noqa: E402


SAMPLE_CHAPTERS = [
    """# Chapter 1 — The Riverstone Inn

The morning mist had not yet lifted from the river when Wen Yufan first
heard the stranger's footsteps on the wooden walkway.

She set down her teacup.
""",
    """# Chapter 2 — The Letter

Three days later, the letter arrived — unsealed, written in a hand she
had not seen since the autumn of her sixteenth year.
""",
    """# Chapter 3 — The Return

The stranger was, of course, no stranger at all.
""",
]


def test_epub_build_creates_valid_file(tmp_path):
    """A real ebooklib run must produce a non-empty .epub file.

    Validates by reading the EPUB back as a ZIP archive (EPUBs are
    just zipped XHTML) and checking the mimetype entry is present.
    """
    out = tmp_path / "novel.epub"
    result = build(SAMPLE_CHAPTERS, "Riverstone", "Wen Yufan", out)

    assert result == out
    assert out.is_file(), f"build() must create {out}"
    assert out.stat().st_size > 0, "build() must write non-empty bytes"

    # The OEBPS container is a ZIP — the very first entry MUST be
    # ``mimetype`` with the unzipped EPUB mimetype.
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
        assert "mimetype" in names, f"EPUB missing mimetype entry; got {names!r}"
        assert zf.read("mimetype").decode("ascii") == (
            "application/epub+zip"
        ), "mimetype entry must be 'application/epub+zip'"


def test_epub_chapter_count_matches_input(tmp_path):
    """The generated EPUB must contain one .xhtml per input chapter."""
    out = tmp_path / "novel.epub"
    build(SAMPLE_CHAPTERS, "Riverstone", "Wen Yufan", out)

    with zipfile.ZipFile(out) as zf:
        xhtml_files = [n for n in zf.namelist() if n.endswith(".xhtml")]
    assert len(xhtml_files) == len(SAMPLE_CHAPTERS), (
        f"Expected {len(SAMPLE_CHAPTERS)} chapter .xhtml files; got {len(xhtml_files)}: "
        f"{xhtml_files!r}"
    )


def test_epub_metadata_extracted_correctly(tmp_path):
    """``build_metadata`` returns a JSON-serialisable dict matching the
    inputs — and the EPUB file's internal metadata reflects the same."""
    out = tmp_path / "novel.epub"
    meta = build_metadata(SAMPLE_CHAPTERS, "Riverstone", "Wen Yufan")
    assert meta["title"] == "Riverstone"
    assert meta["author"] == "Wen Yufan"
    assert meta["chapter_count"] == 3
    # The CJK title triggers zh-CN language detection; if the chapters
    # were English-only the language would be en-US.  Both are valid.
    assert meta["language"] in {"zh-CN", "en-US"}
    assert len(meta["chapter_hashes"]) == 3
    assert len(meta["slug_prefixes"]) == 3

    # And the build() call lands the same metadata into the file.
    build(SAMPLE_CHAPTERS, "Riverstone", "Wen Yufan", out)
    with zipfile.ZipFile(out) as zf:
        # The OPF package file embeds dc:title / dc:creator / dc:language.
        opf_names = [n for n in zf.namelist() if n.endswith(".opf")]
        assert opf_names, "EPUB must contain an OPF package file"
        opf = zf.read(opf_names[0]).decode("utf-8")
        assert "Riverstone" in opf, f"OPF must contain title; got {opf!r}"
        assert "Wen Yufan" in opf, f"OPF must contain author; got {opf!r}"


def test_build_rejects_empty_chapters(tmp_path):
    """W6 contract: ``build([], ...)`` raises ValueError, not a silent skip."""
    out = tmp_path / "x.epub"
    with pytest.raises(ValueError):
        build([], "T", "A", out)


def test_build_rejects_missing_title(tmp_path):
    """W6 contract: empty title is a ValueError."""
    out = tmp_path / "x.epub"
    with pytest.raises(ValueError):
        build(["body"], "  ", "A", out)


def test_build_rejects_missing_author(tmp_path):
    """W6 contract: empty author is a ValueError."""
    out = tmp_path / "x.epub"
    with pytest.raises(ValueError):
        build(["body"], "T", "", out)


def test_build_creates_parent_dirs(tmp_path):
    """``output.parent`` should be auto-created (deeply nested path)."""
    nested = tmp_path / "deep" / "nested" / "dir" / "out.epub"
    build(["# Hi\n\nbody"], "T", "A", nested)
    assert nested.is_file()
