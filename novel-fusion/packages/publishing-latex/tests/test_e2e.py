"""End-to-end tests for the L8 publishing-latex pipeline (W5).

These tests exercise the full W3-W5 surface:

* Multi-template compile with all 5 templates
* 3-chapter PDF publish via the real ``pandoc.compile`` subprocess
  (skipped when ``pandoc`` is not on PATH)
* Pipeline output naming conventions
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import pandoc, pipeline  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

_TEMPLATE_NAMES = [
    "novel-classic.tex",
    "novel-webmodern.tex",
    "short-story.tex",
    "anthology.tex",
    "academic-paper.tex",
]


def _pandoc_binary_available() -> bool:
    """True iff the ``pandoc`` binary is on PATH and responds to ``--version``."""
    if shutil.which("pandoc") is None:
        return False
    try:
        result = subprocess.run(
            ["pandoc", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


# ---------------------------------------------------------------------------
# 1. Real PDF publish — skipped if pandoc isn't installed.
# ---------------------------------------------------------------------------
@pytest.mark.skipif(
    not _pandoc_binary_available(),
    reason="pandoc binary not installed; install from https://pandoc.org to run E2E",
)
def test_publish_3_chapter_novel_to_pdf(tmp_path: Path) -> None:
    """End-to-end: copy 3-chapter fixture, run pipeline.publish(), expect PDFs."""
    # Lay out a fake project under tmp_path.
    chapters_dir = tmp_path / "正文" / "chapters"
    chapters_dir.mkdir(parents=True)
    src_dir = _FIXTURES / "three-chapter-novel"
    for src in sorted(src_dir.glob("*.md")):
        (chapters_dir / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8"
        )

    output_dir = pipeline.publish(tmp_path, format="pdf")
    assert output_dir == (tmp_path / "出版" / "pdf").resolve()
    pdfs = list(output_dir.glob("*.pdf"))
    assert len(pdfs) == 3
    for pdf in pdfs:
        assert pdf.stat().st_size > 0, f"empty PDF: {pdf}"


# ---------------------------------------------------------------------------
# 2. All 5 templates compile against sample-chapter.md.
# ---------------------------------------------------------------------------
@pytest.mark.skipif(
    not _pandoc_binary_available(),
    reason="pandoc binary not installed; install from https://pandoc.org to run E2E",
)
def test_all_5_templates_compile_with_sample_chapter(tmp_path: Path) -> None:
    """Each of the 5 templates compiles the sample chapter to a non-empty PDF."""
    sample = _FIXTURES / "sample-chapter.md"
    assert sample.is_file()
    sample_md = sample.read_text(encoding="utf-8")

    for tpl_name in _TEMPLATE_NAMES:
        tpl = _TEMPLATES_DIR / tpl_name
        assert tpl.is_file(), f"missing template: {tpl_name}"
        out = tmp_path / f"{tpl.stem}.pdf"
        pandoc.compile(
            chapter_md=sample_md,
            template=str(tpl),
            output_path=out,
        )
        assert out.is_file(), f"template {tpl_name} did not produce a file"
        assert out.stat().st_size > 0, f"template {tpl_name} produced empty file"


# ---------------------------------------------------------------------------
# 3. Pipeline output path naming convention (no real pandoc needed).
# ---------------------------------------------------------------------------
def test_pipeline_output_path_has_pdf_extension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``pipeline.publish(format='pdf')`` writes files ending in ``.pdf``."""
    chapters_dir = tmp_path / "正文" / "chapters"
    chapters_dir.mkdir(parents=True)
    (chapters_dir / "01-开篇.md").write_text("# hi\n\nbody\n", encoding="utf-8")

    def _fake_compile(chapter_md: str, template: str, output_path: Path) -> Path:
        # Actually write a stub PDF file so downstream assertions work.
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"%PDF-1.4\n% stub\n")
        return output_path

    monkeypatch.setattr(pipeline, "compile", _fake_compile)

    out_dir = pipeline.publish(tmp_path, format="pdf")
    written = list(out_dir.iterdir())
    assert written, "publish() should have written at least one file"
    for p in written:
        assert p.suffix == ".pdf", f"unexpected extension: {p}"