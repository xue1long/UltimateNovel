"""V1.8 / ADR-0024 §6 — publishing-latex emits WS ProgressEvent on completion.

Uses ``mock.patch`` on ``web_monolith.ws.emit_publishing_event`` so tests don't
need a real EventBus. The publishing packages use a lazy
``from web_monolith.ws import emit_publishing_event`` inside the function
body — we inject a stub ``web_monolith.ws`` into ``sys.modules`` so the
patch target resolves.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest import mock

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_latex import bib, index, multi_volume, pipeline  # noqa: E402


def _install_ws_stub(monkeypatch) -> mock.MagicMock:
    """Install a stub ``web_monolith.ws`` module with a mock
    ``emit_publishing_event`` on it. Returns the mock so the caller can
    assert on it.

    The stub is added to ``sys.modules`` so the lazy ``from web_monolith.ws
    import emit_publishing_event`` inside the publishing functions finds
    the (mocked) attribute.
    """
    mock_emit = mock.MagicMock(return_value=1)
    ws_pkg = types.ModuleType("web_monolith")
    ws_mod = types.ModuleType("web_monolith.ws")
    ws_mod.emit_publishing_event = mock_emit  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "web_monolith", ws_pkg)
    monkeypatch.setitem(sys.modules, "web_monolith.ws", ws_mod)
    return mock_emit


def _make_project(tmp_path: Path, chapter_names: list[str]) -> Path:
    chapters_dir = tmp_path / "正文" / "chapters"
    chapters_dir.mkdir(parents=True)
    for name in chapter_names:
        (chapters_dir / name).write_text(
            f"# {name}\n\nchapter body for {name}\n",
            encoding="utf-8",
        )
    return tmp_path


def test_pipeline_publish_emits_pdf_exported_event(tmp_path, monkeypatch):
    """``pipeline.publish`` emits a ``pdf-exported`` ProgressEvent."""
    project = _make_project(tmp_path, ["01-开篇.md", "02-冲突.md"])
    monkeypatch.setattr(pipeline, "compile", mock.Mock(return_value=tmp_path / "out.pdf"))
    mock_emit = _install_ws_stub(monkeypatch)

    pipeline.publish(project, format="pdf")

    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "pdf-exported"
    assert kwargs["project_id"] == project.name
    assert kwargs["chapter_id"] == "*"
    assert kwargs["payload"]["volume_count"] == 1
    assert kwargs["payload"]["total_chapters"] == 2
    assert str(kwargs["payload"]["output_dir"]).endswith("pdf")


def test_multi_volume_publish_emits_pdf_exported_per_volume(tmp_path, monkeypatch):
    """``multi_volume.multi_volume_publish`` emits one ``pdf-exported`` per volume."""
    project = _make_project(tmp_path, ["01-开篇.md", "02-冲突.md", "03-终章.md"])
    monkeypatch.setattr(multi_volume, "compile", mock.Mock())
    monkeypatch.setattr(multi_volume, "is_available", mock.Mock(return_value=True))
    mock_emit = _install_ws_stub(monkeypatch)

    specs = [
        {"volume_name": "vol-1", "start_chapter": 1, "end_chapter": 2},
        {"volume_name": "vol-2", "start_chapter": 3, "end_chapter": 3},
    ]
    multi_volume.multi_volume_publish(project, specs, format="pdf")

    assert mock_emit.call_count == 2
    emitted_names = [call.kwargs["payload"]["volume_name"] for call in mock_emit.call_args_list]
    assert emitted_names == ["vol-1", "vol-2"]


def test_resolve_bibliography_emits_chapter_rendered_event(tmp_path, monkeypatch):
    """``bib.resolve_bibliography`` emits a ``chapter-rendered`` ProgressEvent."""
    bib_file = tmp_path / "sample.bib"
    bib_file.write_text(
        "@article{key2024novel,\n"
        "  author = {Li Wei},\n"
        "  title = {Novel Fusion Architectures},\n"
        "  journal = {J. Comp. Fiction},\n"
        "  year = {2024},\n"
        "}\n",
        encoding="utf-8",
    )
    mock_emit = _install_ws_stub(monkeypatch)

    result = bib.resolve_bibliography(bib_file)

    assert "key2024novel" in result
    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "chapter-rendered"
    assert kwargs["payload"]["stage"] == "bibliography-resolved"
    assert kwargs["payload"]["citation_count"] >= 1


def test_build_index_emits_chapter_rendered_event(tmp_path, monkeypatch):
    """``index.build_index`` emits a ``chapter-rendered`` ProgressEvent."""
    ch1 = tmp_path / "01-开篇.md"
    ch1.write_text("林远 first chapter 林远 appears twice 长安市\n", encoding="utf-8")
    out = tmp_path / "index.md"
    mock_emit = _install_ws_stub(monkeypatch)

    index.build_index([ch1], out)

    assert out.is_file()
    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "chapter-rendered"
    assert kwargs["payload"]["stage"] == "index-built"
    assert kwargs["payload"]["index_entries"] >= 1
    assert kwargs["payload"]["chapters_scanned"] == 1
