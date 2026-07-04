"""Tests for the W3 LaTeX templates (novel-webmodern, short-story,
anthology, academic-paper).

Each test verifies that ``pandoc.compile`` invokes pandoc with the
correct ``--template=<path>`` flag for the matching ``.tex`` file under
``templates/``.  The actual pandoc subprocess is mocked so tests run
without a real ``pandoc`` binary.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import pandoc  # noqa: E402

_TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"


def _compile_with_template(template_name: str, tmp_path: Path) -> str:
    """Invoke ``pandoc.compile`` with ``template_name`` (no real pandoc).

    Returns the value of ``--template=<path>`` that was passed to the
    mocked subprocess so the calling test can assert against it.
    """
    template = _TEMPLATES_DIR / template_name
    assert template.is_file(), f"missing template: {template}"

    output = tmp_path / "out.pdf"
    fake_proc = mock.Mock(returncode=0, stderr="", stdout="")
    run_mock = mock.Mock(return_value=fake_proc)
    with mock.patch.object(pandoc.subprocess, "run", run_mock), \
         mock.patch.object(pandoc, "is_available", lambda: True):
        pandoc.compile(
            chapter_md="# heading\n\nbody",
            template=str(template),
            output_path=output,
        )

    cmd = run_mock.call_args[0][0]
    template_arg = next(c for c in cmd if c.startswith("--template="))
    return template_arg


def test_template_novel_webmodern_renders(tmp_path: Path) -> None:
    """``novel-webmodern.tex`` compiles via pandoc with the correct template."""
    arg = _compile_with_template("novel-webmodern.tex", tmp_path)
    assert arg.endswith("novel-webmodern.tex")
    # Sanity: file is real LaTeX (contains \documentclass).
    assert r"\documentclass" in (_TEMPLATES_DIR / "novel-webmodern.tex").read_text(
        encoding="utf-8"
    )


def test_template_short_story_renders(tmp_path: Path) -> None:
    """``short-story.tex`` compiles via pandoc with the correct template."""
    arg = _compile_with_template("short-story.tex", tmp_path)
    assert arg.endswith("short-story.tex")
    text = (_TEMPLATES_DIR / "short-story.tex").read_text(encoding="utf-8")
    # 1.5x line spacing via \linespread{1.5}
    assert r"\linespread{1.5}" in text
    assert r"\documentclass" in text


def test_template_anthology_renders(tmp_path: Path) -> None:
    """``anthology.tex`` compiles via pandoc with the correct template."""
    arg = _compile_with_template("anthology.tex", tmp_path)
    assert arg.endswith("anthology.tex")
    text = (_TEMPLATES_DIR / "anthology.tex").read_text(encoding="utf-8")
    # Anthology uses memoir with TOC at depth 1.
    assert r"\tableofcontents" in text
    assert "{memoir}" in text


def test_template_academic_paper_renders(tmp_path: Path) -> None:
    """``academic-paper.tex`` compiles via pandoc with the correct template."""
    arg = _compile_with_template("academic-paper.tex", tmp_path)
    assert arg.endswith("academic-paper.tex")
    text = (_TEMPLATES_DIR / "academic-paper.tex").read_text(encoding="utf-8")
    # Academic: \maketitle + abstract + thebibliography.
    assert r"\maketitle" in text
    assert "abstract" in text
    assert "thebibliography" in text


def test_template_novel_classic_still_works(tmp_path: Path) -> None:
    """The W1 ``novel-classic.tex`` template still renders (no regression)."""
    arg = _compile_with_template("novel-classic.tex", tmp_path)
    assert arg.endswith("novel-classic.tex")
    assert "{memoir}" in (_TEMPLATES_DIR / "novel-classic.tex").read_text(
        encoding="utf-8"
    )