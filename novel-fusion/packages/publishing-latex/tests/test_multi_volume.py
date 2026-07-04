"""Tests for the W4 multi_volume, bib, and index modules."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from unittest import mock

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import multi_volume, bib, index  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _make_project(tmp_path: Path, chapter_names: list[str]) -> Path:
    """Lay out a fake novel-fusion project under tmp_path/正文/chapters/."""
    chapters_dir = tmp_path / "正文" / "chapters"
    chapters_dir.mkdir(parents=True)
    for name in chapter_names:
        (chapters_dir / name).write_text(
            f"# {name}\n\nbody for {name}\n", encoding="utf-8"
        )
    return tmp_path


def test_multi_volume_publish_splits_correctly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``multi_volume_publish`` partitions chapters per ``volume_specs``."""
    project = _make_project(
        tmp_path,
        ["01-开篇.md", "02-冲突.md", "03-高潮.md", "04-结局.md"],
    )
    monkeypatch.setattr(multi_volume, "is_available", lambda: True)

    # Track which chapter basenames were passed to compile via output_path.
    written: list[Path] = []

    def _fake_compile(chapter_md: str, template: str, output_path: Path) -> Path:
        out = Path(output_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"%PDF-1.4\n")
        written.append(out)
        return out

    monkeypatch.setattr(multi_volume, "compile", _fake_compile)

    out_paths = multi_volume.multi_volume_publish(
        project,
        [
            {"volume_name": "v1-opening", "start_chapter": 1, "end_chapter": 2},
            {"volume_name": "v2-ending", "start_chapter": 3, "end_chapter": 4},
        ],
    )

    # 2 volumes, each containing 2 chapters -> 4 pandoc.compile calls.
    assert len(written) == 4
    written_names = sorted(p.name for p in written)
    assert written_names == [
        "01-开篇.pdf", "02-冲突.pdf", "03-高潮.pdf", "04-结局.pdf",
    ]
    # Volume 1 contains 01-开篇 and 02-冲突.
    v1 = project / "出版" / "multi" / "v1-opening"
    assert (v1 / "01-开篇.pdf").is_file()
    assert (v1 / "02-冲突.pdf").is_file()
    # Volume 2 contains 03-高潮 and 04-结局.
    v2 = project / "出版" / "multi" / "v2-ending"
    assert (v2 / "03-高潮.pdf").is_file()
    assert (v2 / "04-结局.pdf").is_file()


def test_multi_volume_publish_returns_n_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Returns one path per volume, matching the spec count."""
    project = _make_project(tmp_path, ["01-a.md", "02-b.md", "03-c.md"])
    monkeypatch.setattr(multi_volume, "is_available", lambda: True)
    monkeypatch.setattr(multi_volume, "compile", mock.Mock())

    out_paths = multi_volume.multi_volume_publish(
        project,
        [
            {"volume_name": "alpha", "start_chapter": 1, "end_chapter": 2},
            {"volume_name": "beta", "start_chapter": 3, "end_chapter": 3},
        ],
    )
    assert len(out_paths) == 2
    assert all(isinstance(p, Path) for p in out_paths)
    assert {p.name for p in out_paths} == {"alpha", "beta"}


def test_multi_volume_overlap_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Overlapping volume ranges raise ``VolumeSpecError``."""
    project = _make_project(tmp_path, ["01-a.md", "02-b.md"])
    monkeypatch.setattr(multi_volume, "is_available", lambda: True)
    monkeypatch.setattr(multi_volume, "compile", mock.Mock())

    with pytest.raises(multi_volume.VolumeSpecError) as exc_info:
        multi_volume.multi_volume_publish(
            project,
            [
                {"volume_name": "x", "start_chapter": 1, "end_chapter": 2},
                {"volume_name": "y", "start_chapter": 2, "end_chapter": 2},
            ],
        )
    assert "overlap" in str(exc_info.value).lower()


def test_resolve_bibliography_returns_citations(tmp_path: Path) -> None:
    """``resolve_bibliography`` returns the citation_key -> formatted map."""
    bib_path = _FIXTURES / "sample.bib"
    assert bib_path.is_file()
    full = bib.resolve_bibliography(bib_path)
    assert isinstance(full, dict)
    assert "key2024novel" in full
    # Restricting to a subset works.
    subset = bib.resolve_bibliography(bib_path, citations=["key2023handbook"])
    assert set(subset.keys()) == {"key2023handbook"}
    # Formatted entry contains the author + title fragments.
    assert "Li Wei" in full["key2024novel"]
    assert "Novel Fusion" in full["key2024novel"]


def test_resolve_bibliography_handles_missing_keys(tmp_path: Path) -> None:
    """Unknown citation keys are silently dropped (not raised)."""
    bib_path = _FIXTURES / "sample.bib"
    result = bib.resolve_bibliography(bib_path, citations=["key2024novel", "nope"])
    assert "key2024novel" in result
    assert "nope" not in result


def test_build_index_extracts_names(tmp_path: Path) -> None:
    """``build_index`` writes an alphabetical Markdown index of names."""
    chapters = sorted((_FIXTURES / "chapters-for-index").glob("*.md"))
    assert len(chapters) >= 2
    out = tmp_path / "index.md"

    result = index.build_index(chapters, out)
    assert result == out.resolve()
    assert out.is_file()

    text = out.read_text(encoding="utf-8")
    # 林远 appears in both chapters — first-seen chapter wins.
    assert "林远" in text
    # 王芳 / 司马懿 appear at least once.
    assert "王芳" in text
    assert "司马懿" in text
    # 南山镇 (place) appears.
    assert "南山镇" in text
    # East Lake island.
    assert "东湖岛" in text
    # Sorted alphabetically (by codepoint for CJK).
    lines = [ln for ln in text.splitlines() if ln.startswith("- ")]
    names_in_order = [re.match(r"- (.+?):", ln).group(1) for ln in lines]
    assert names_in_order == sorted(names_in_order)