"""V1.7 S3 W7 — MCP publishing-pipeline tool tests (ADR-0023 §4).

Validates the 3 new tools added to the V1.6 MCP server:

  * ``export_pdf(project_id)``       — publishing_latex.pipeline.publish
  * ``export_epub(project_id, ...)`` — publishing_epub_tts.epub.build
  * ``tts_chapter(..., backend=...)``— edge OR elevenlabs dispatch

All three are tested:

  1. Catalogue membership (3 tests) — the tools appear in
     ``tools/list`` and declare a JSON inputSchema.
  2. Dispatcher branch (3 tests) — the matching ``tools/call`` reaches
     the right ``publishing_*`` function.  The downstream functions are
     mocked so the test is hermetic and doesn't need a real L2 store.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_PKG_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PKG_ROOT / "src"
sys.path.insert(0, str(_SRC))

from novel_fusion_skill_pack.mcp_server import (  # noqa: E402
    TOOL_CATALOGUE,
    _dispatch_tool,
    _handle,
)


# ---------------------------------------------------------------------------
# Catalogue membership
# ---------------------------------------------------------------------------


def _tool_names() -> list[str]:
    return [t["name"] for t in TOOL_CATALOGUE]


def test_export_pdf_tool_in_catalogue():
    """``export_pdf`` must be in TOOL_CATALOGUE with an object inputSchema."""
    assert "export_pdf" in _tool_names()
    tool = next(t for t in TOOL_CATALOGUE if t["name"] == "export_pdf")
    assert "inputSchema" in tool
    assert tool["inputSchema"]["type"] == "object"
    assert "project_id" in tool["inputSchema"].get("required", [])


def test_export_epub_tool_in_catalogue():
    """``export_epub`` must be in TOOL_CATALOGUE with an object inputSchema."""
    assert "export_epub" in _tool_names()
    tool = next(t for t in TOOL_CATALOGUE if t["name"] == "export_epub")
    assert "inputSchema" in tool
    assert tool["inputSchema"]["type"] == "object"
    assert "project_id" in tool["inputSchema"].get("required", [])
    assert "output_path" in tool["inputSchema"].get("required", [])


def test_tts_chapter_tool_in_catalogue():
    """``tts_chapter`` must be in TOOL_CATALOGUE with the W7 schema."""
    assert "tts_chapter" in _tool_names()
    tool = next(t for t in TOOL_CATALOGUE if t["name"] == "tts_chapter")
    schema = tool["inputSchema"]
    assert schema["type"] == "object"
    assert "voice_or_voice_id" in schema["required"]
    assert "output_path" in schema["required"]
    # ``backend`` must be a one-of enum.
    backend_prop = schema["properties"]["backend"]
    assert backend_prop["enum"] == ["edge", "elevenlabs"]
    assert backend_prop["default"] == "edge"


def test_tools_list_includes_all_three_publishing_tools():
    """End-to-end ``tools/list`` JSON-RPC returns the W7 catalogue."""
    resp = _handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = [t["name"] for t in resp["result"]["tools"]]
    assert {"export_pdf", "export_epub", "tts_chapter"} <= set(names)


# ---------------------------------------------------------------------------
# Dispatcher branches (mocked downstream)
# ---------------------------------------------------------------------------


def test_export_pdf_dispatch_calls_publishing_latex(monkeypatch, tmp_path):
    """``tools/call`` for export_pdf must delegate to publishing_latex.pipeline.publish."""
    project_root = tmp_path / "proj-root"
    project_root.mkdir()
    (project_root / "正文" / "chapters").mkdir(parents=True)
    (project_root / "正文" / "chapters" / "01.md").write_text(
        "# Ch 1\n\nbody", encoding="utf-8"
    )

    # _resolve_project_root must return our project_root; stub it.
    import novel_fusion_skill_pack.mcp_server as srv

    monkeypatch.setattr(srv, "_resolve_project_root", lambda pid: project_root)
    monkeypatch.setattr(srv, "_collect_chapter_bodies", lambda pid: [])

    captured: dict = {}

    def _fake_publish(root, fmt):
        captured["root"] = str(root)
        captured["format"] = fmt
        return root / "出版" / fmt

    # The dispatcher imports publishing_latex.pipeline inside the function
    # body, so we have to mock the import via sys.modules.
    import types
    fake_mod = types.ModuleType("publishing_latex.pipeline")
    fake_mod.publish = _fake_publish
    sys.modules["publishing_latex.pipeline"] = fake_mod
    # Also create the package so the relative import works.
    fake_pkg = types.ModuleType("publishing_latex")
    fake_pkg.__path__ = []  # mark as package
    sys.modules["publishing_latex"] = fake_pkg
    try:
        result = _dispatch_tool(
            "export_pdf",
            {"project_id": "proj-7", "output_path": ""},
        )
    finally:
        sys.modules.pop("publishing_latex.pipeline", None)
        sys.modules.pop("publishing_latex", None)

    assert "error" not in result, f"export_pdf returned error: {result}"
    assert captured.get("root") == str(project_root.resolve())
    assert captured.get("format") == "pdf"
    assert result["project_id"] == "proj-7"
    assert "output_dir" in result


def test_export_epub_dispatch_calls_publishing_epub_tts(monkeypatch, tmp_path):
    """``tools/call`` for export_epub must reach publishing_epub_tts.epub.build."""
    chapters = [
        {"id": "ch_1", "title": "Chapter 1", "body_md": "# Ch 1\n\nbody 1"},
        {"id": "ch_2", "title": "Chapter 2", "body_md": "# Ch 2\n\nbody 2"},
    ]

    import novel_fusion_skill_pack.mcp_server as srv

    monkeypatch.setattr(srv, "_collect_chapter_bodies", lambda pid: chapters)

    captured: dict = {}

    def _fake_build(chapter_bodies, title, author, output):
        captured["chapters"] = list(chapter_bodies)
        captured["title"] = title
        captured["author"] = author
        captured["output"] = str(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"FAKE_EPUB")
        return output

    import types
    fake_mod = types.ModuleType("publishing_epub_tts.epub")
    fake_mod.build = _fake_build
    fake_pkg = types.ModuleType("publishing_epub_tts")
    fake_pkg.__path__ = []
    sys.modules["publishing_epub_tts"] = fake_pkg
    sys.modules["publishing_epub_tts.epub"] = fake_mod
    try:
        out_path = str(tmp_path / "out.epub")
        result = _dispatch_tool(
            "export_epub",
            {"project_id": "proj-9", "output_path": out_path,
             "title": "T", "author": "A"},
        )
    finally:
        sys.modules.pop("publishing_epub_tts.epub", None)
        sys.modules.pop("publishing_epub_tts", None)

    assert "error" not in result, f"export_epub returned error: {result}"
    assert captured["chapters"] == ["# Ch 1\n\nbody 1", "# Ch 2\n\nbody 2"]
    assert captured["title"] == "T"
    assert captured["author"] == "A"
    assert result["chapter_count"] == 2
    assert result["output_path"].endswith("out.epub")


def test_tts_chapter_dispatch_chooses_backend_edge(monkeypatch, tmp_path):
    """tts_chapter with backend='edge' must call tts_edge.synthesize."""
    import novel_fusion_skill_pack.mcp_server as srv

    captured: dict = {}

    def _fake_edge_synth(text, voice, output, **kwargs):
        captured["backend"] = "edge"
        captured["text"] = text
        captured["voice"] = voice
        captured["output"] = str(output)
        return output

    import types
    fake_mod = types.ModuleType("publishing_epub_tts.tts_edge")
    fake_mod.synthesize = _fake_edge_synth
    fake_pkg = types.ModuleType("publishing_epub_tts")
    fake_pkg.__path__ = []
    sys.modules["publishing_epub_tts"] = fake_pkg
    sys.modules["publishing_epub_tts.tts_edge"] = fake_mod
    try:
        result = _dispatch_tool(
            "tts_chapter",
            {
                "text": "hello",
                "backend": "edge",
                "voice_or_voice_id": "zh-CN-XiaoxiaoNeural",
                "output_path": str(tmp_path / "out.mp3"),
            },
        )
    finally:
        sys.modules.pop("publishing_epub_tts.tts_edge", None)
        sys.modules.pop("publishing_epub_tts", None)

    assert "error" not in result, f"tts_chapter(edge) error: {result}"
    assert captured.get("backend") == "edge"
    assert captured.get("voice") == "zh-CN-XiaoxiaoNeural"
    assert result["backend"] == "edge"
    assert result["voice"] == "zh-CN-XiaoxiaoNeural"


def test_tts_chapter_dispatch_chooses_backend_elevenlabs(monkeypatch, tmp_path):
    """tts_chapter with backend='elevenlabs' must call tts_elevenlabs.synthesize."""
    import novel_fusion_skill_pack.mcp_server as srv

    captured: dict = {}

    def _fake_el_synth(text, voice_id, api_key, output, **kwargs):
        captured["backend"] = "elevenlabs"
        captured["text"] = text
        captured["voice_id"] = voice_id
        captured["api_key"] = api_key
        captured["output"] = str(output)
        return output

    import types
    fake_mod = types.ModuleType("publishing_epub_tts.tts_elevenlabs")
    fake_mod.synthesize = _fake_el_synth
    fake_pkg = types.ModuleType("publishing_epub_tts")
    fake_pkg.__path__ = []
    sys.modules["publishing_epub_tts"] = fake_pkg
    sys.modules["publishing_epub_tts.tts_elevenlabs"] = fake_mod
    try:
        result = _dispatch_tool(
            "tts_chapter",
            {
                "text": "hello world",
                "backend": "elevenlabs",
                "voice_or_voice_id": "21m00Tcm4TlvDq8ikWAM",
                "output_path": str(tmp_path / "eleven.mp3"),
                "api_key": "xi-test-key",
            },
        )
    finally:
        sys.modules.pop("publishing_epub_tts.tts_elevenlabs", None)
        sys.modules.pop("publishing_epub_tts", None)

    assert "error" not in result, f"tts_chapter(elevenlabs) error: {result}"
    assert captured.get("backend") == "elevenlabs"
    assert captured.get("voice_id") == "21m00Tcm4TlvDq8ikWAM"
    assert captured.get("api_key") == "xi-test-key"
    assert result["backend"] == "elevenlabs"
    assert result["voice_id"] == "21m00Tcm4TlvDq8ikWAM"


def test_tts_chapter_dispatch_elevenlabs_uses_env_api_key(monkeypatch, tmp_path, capsys):
    """When ``api_key`` is empty, tts_chapter must fall back to ELEVENLABS_API_KEY."""
    import novel_fusion_skill_pack.mcp_server as srv

    captured: dict = {}

    def _fake_el_synth(text, voice_id, api_key, output, **kwargs):
        captured["api_key"] = api_key
        return output

    import types
    fake_mod = types.ModuleType("publishing_epub_tts.tts_elevenlabs")
    fake_mod.synthesize = _fake_el_synth
    fake_pkg = types.ModuleType("publishing_epub_tts")
    fake_pkg.__path__ = []
    sys.modules["publishing_epub_tts"] = fake_pkg
    sys.modules["publishing_epub_tts.tts_elevenlabs"] = fake_mod
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-from-env")
    try:
        result = _dispatch_tool(
            "tts_chapter",
            {
                "text": "hello",
                "backend": "elevenlabs",
                "voice_or_voice_id": "v1",
                "output_path": str(tmp_path / "out.mp3"),
                # api_key intentionally omitted
            },
        )
    finally:
        sys.modules.pop("publishing_epub_tts.tts_elevenlabs", None)
        sys.modules.pop("publishing_epub_tts", None)

    assert "error" not in result
    assert captured.get("api_key") == "xi-from-env"


def test_tts_chapter_dispatch_elevenlabs_missing_key_surfaces_error(tmp_path):
    """When both ``api_key`` and the env var are empty, tts_chapter must
    surface a clean error (NOT crash with a stack trace)."""
    import os
    import types

    # Make the real publishing_epub_tts.tts_elevenlabs importable so the
    # fake ``synthesize`` can raise the genuine MissingApiKeyError.
    _epub_src = (
        Path(_PKG_ROOT).resolve().parents[1] / "publishing-epub-tts" / "src"
    )
    if str(_epub_src) not in sys.path:
        sys.path.insert(0, str(_epub_src))

    def _raise_missing_key(text, voice_id, api_key, output, **kw):
        from publishing_epub_tts.tts_elevenlabs import MissingApiKeyError
        raise MissingApiKeyError(
            "ElevenLabs api_key is required (got empty/whitespace)."
        )

    fake_mod = types.ModuleType("publishing_epub_tts.tts_elevenlabs")
    fake_mod.synthesize = _raise_missing_key
    fake_pkg = types.ModuleType("publishing_epub_tts")
    fake_pkg.__path__ = []
    sys.modules["publishing_epub_tts"] = fake_pkg
    sys.modules["publishing_epub_tts.tts_elevenlabs"] = fake_mod

    saved = os.environ.pop("ELEVENLABS_API_KEY", None)
    try:
        result = _dispatch_tool(
            "tts_chapter",
            {
                "text": "hello",
                "backend": "elevenlabs",
                "voice_or_voice_id": "v1",
                "output_path": str(tmp_path / "out.mp3"),
            },
        )
    finally:
        if saved is not None:
            os.environ["ELEVENLABS_API_KEY"] = saved
        sys.modules.pop("publishing_epub_tts.tts_elevenlabs", None)
        sys.modules.pop("publishing_epub_tts", None)

    assert "error" in result, f"expected error, got {result}"
    assert "api_key" in result["error"].lower() or "MissingApiKey" in result["error"]
