"""Tests for the L8 publishing_latex.pipeline end-to-end orchestrator."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import pipeline  # noqa: E402


def _make_project(tmp_path: Path, chapter_names: list[str]) -> Path:
    """Lay out a fake novel-fusion project under tmp_path/正文/chapters/."""
    chapters_dir = tmp_path / "正文" / "chapters"
    chapters_dir.mkdir(parents=True)
    for name in chapter_names:
        (chapters_dir / name).write_text(
            f"# {name}\n\nchapter body for {name}\n",
            encoding="utf-8",
        )
    return tmp_path


def test_publish_iterates_chapters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``publish`` calls ``pandoc.compile`` once per chapter in the project."""
    project = _make_project(tmp_path, ["01-开篇.md", "02-冲突.md"])

    compile_mock = mock.Mock(return_value=tmp_path / "出版" / "pdf" / "out.pdf")
    monkeypatch.setattr(pipeline, "compile", compile_mock)

    output_dir = pipeline.publish(project, format="pdf")

    assert compile_mock.call_count == 2
    # First call's markdown body matches the first chapter.
    first_call_kwargs = compile_mock.call_args_list[0].kwargs
    assert "01-开篇" in first_call_kwargs["chapter_md"]
    # Second call's markdown body matches the second chapter.
    second_call_kwargs = compile_mock.call_args_list[1].kwargs
    assert "02-冲突" in second_call_kwargs["chapter_md"]
    # Output directory is the canonical W1 path.
    assert output_dir == (project / "出版" / "pdf").resolve()
    assert output_dir.is_dir()


def test_publish_returns_output_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``publish`` returns a ``pathlib.Path`` pointing at ``<project>/出版/pdf/``."""
    project = _make_project(tmp_path, ["01-开篇.md"])

    monkeypatch.setattr(
        pipeline,
        "compile",
        mock.Mock(return_value=tmp_path / "out.pdf"),
    )

    result = pipeline.publish(project, format="pdf")

    assert isinstance(result, Path)
    assert result.name == "pdf"
    assert result.parent.name == "出版"
    assert result.parent.parent.resolve() == project.resolve()


def test_publish_missing_chapters_dir_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A project without ``正文/chapters/`` raises ``FileNotFoundError``."""
    monkeypatch.setattr(pipeline, "compile", mock.Mock())

    with pytest.raises(FileNotFoundError) as exc_info:
        pipeline.publish(tmp_path, format="pdf")
    # The error message names the missing chapters directory.
    assert "chapters" in str(exc_info.value)


def test_publish_skips_non_markdown_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``publish`` only feeds ``.md`` files to pandoc — ``.DS_Store`` and friends are ignored."""
    project = _make_project(tmp_path, ["01-开篇.md"])
    chapters_dir = project / "正文" / "chapters"
    (chapters_dir / ".DS_Store").write_text("binary garbage", encoding="utf-8")
    (chapters_dir / "notes.txt").write_text("scratch", encoding="utf-8")

    compile_mock = mock.Mock(return_value=tmp_path / "out.pdf")
    monkeypatch.setattr(pipeline, "compile", compile_mock)

    pipeline.publish(project, format="pdf")
    assert compile_mock.call_count == 1
