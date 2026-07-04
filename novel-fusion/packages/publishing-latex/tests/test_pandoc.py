"""Tests for the L8 publishing_latex.pandoc subprocess wrapper."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

# Prepend the package's own src/ to sys.path so ``import publishing_latex``
# works without an editable install (mirrors V1.6 web-monolith conftest).
_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import pandoc  # noqa: E402


def test_is_available_returns_bool(monkeypatch: pytest.MonkeyPatch) -> None:
    """``is_available`` returns True when ``pandoc --version`` exits 0, False otherwise."""
    fake_proc = mock.Mock(returncode=0, stderr="", stdout="pandoc 2.19.2\n")
    monkeypatch.setattr(
        "publishing_latex.pandoc.subprocess.run",
        mock.Mock(return_value=fake_proc),
    )
    monkeypatch.setattr(
        "publishing_latex.pandoc.shutil.which",
        mock.Mock(return_value="/usr/bin/pandoc"),
    )

    assert pandoc.is_available() is True
    assert isinstance(pandoc.is_available(), bool)


def test_compile_calls_pandoc_subprocess(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``compile`` invokes ``pandoc --template=<path>`` with the right args."""
    template = tmp_path / "novel-classic.tex"
    template.write_text("% template", encoding="utf-8")
    output = tmp_path / "ch01.pdf"

    fake_proc = mock.Mock(returncode=0, stderr="", stdout="")
    run_mock = mock.Mock(return_value=fake_proc)
    monkeypatch.setattr("publishing_latex.pandoc.subprocess.run", run_mock)
    monkeypatch.setattr(
        "publishing_latex.pandoc.is_available", lambda: True
    )

    result = pandoc.compile(
        chapter_md="# chapter one\n\nbody text",
        template=str(template),
        output_path=output,
    )

    assert result == output.resolve()
    run_mock.assert_called_once()
    cmd = run_mock.call_args[0][0]
    assert cmd[0] == "pandoc"
    assert "--from=markdown" in cmd
    assert f"--template={template}" in cmd
    assert "--standalone" in cmd
    assert "--pdf-engine=xelatex" in cmd
    # pandoc reads the markdown from stdin (last positional ``-``) and
    # writes the PDF to ``-o <path>`` (the two preceding elements).
    assert cmd[-1] == "-"
    assert cmd[-2] == str(output.resolve())
    assert cmd[-3] == "-o"
    # And the body text was passed through ``input=``.
    assert run_mock.call_args.kwargs.get("input") == "# chapter one\n\nbody text"


def test_compile_raises_when_pandoc_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When ``pandoc`` is missing, ``compile`` raises ``PandocNotInstalledError``."""
    template = tmp_path / "novel-classic.tex"
    template.write_text("% template", encoding="utf-8")
    output = tmp_path / "ch01.pdf"

    monkeypatch.setattr(
        "publishing_latex.pandoc.is_available", lambda: False
    )
    monkeypatch.setattr(
        "publishing_latex.pandoc.shutil.which", lambda _: None
    )

    with pytest.raises(pandoc.PandocNotInstalledError):
        pandoc.compile(
            chapter_md="# body",
            template=str(template),
            output_path=output,
        )


def test_compile_raises_pandoc_compile_error_on_nonzero_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Non-zero exit from pandoc surfaces as ``PandocCompileError``."""
    template = tmp_path / "novel-classic.tex"
    template.write_text("% template", encoding="utf-8")
    output = tmp_path / "ch01.pdf"

    fake_proc = mock.Mock(returncode=2, stderr="Error: no title", stdout="")
    monkeypatch.setattr(
        "publishing_latex.pandoc.subprocess.run",
        mock.Mock(return_value=fake_proc),
    )
    monkeypatch.setattr(
        "publishing_latex.pandoc.is_available", lambda: True
    )

    with pytest.raises(pandoc.PandocCompileError) as exc_info:
        pandoc.compile(
            chapter_md="# body",
            template=str(template),
            output_path=output,
        )
    assert exc_info.value.returncode == 2
    assert "no title" in exc_info.value.stderr
