"""V1.8 / ADR-0024 §6 — publishing-epub-tts emits WS ProgressEvent.

Uses a stub ``web_monolith.ws`` injected into ``sys.modules`` so the lazy
``from web_monolith.ws import emit_publishing_event`` inside the publishing
functions finds a mock to call. No real EventBus needed.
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

from publishing_epub_tts import epub, tts_edge, tts_elevenlabs  # noqa: E402


def _install_ws_stub(monkeypatch) -> mock.MagicMock:
    """Install a stub ``web_monolith.ws`` module with a mock
    ``emit_publishing_event`` on it. Returns the mock so the caller can
    assert on it."""
    mock_emit = mock.MagicMock(return_value=1)
    ws_pkg = types.ModuleType("web_monolith")
    ws_mod = types.ModuleType("web_monolith.ws")
    ws_mod.emit_publishing_event = mock_emit  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "web_monolith", ws_pkg)
    monkeypatch.setitem(sys.modules, "web_monolith.ws", ws_mod)
    return mock_emit


def test_epub_build_emits_epub_built_event(tmp_path, monkeypatch):
    """``epub.build`` emits a ``epub-built`` ProgressEvent (when ebooklib present)."""
    pytest.importorskip("ebooklib")
    pytest.importorskip("markdown")

    out = tmp_path / "out.epub"
    chapters = ["# Chapter 1\nFirst chapter body.\n", "Chapter 2 body."]
    mock_emit = _install_ws_stub(monkeypatch)

    epub.build(chapters, "Test Title", "Test Author", out)

    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "epub-built"
    assert kwargs["payload"]["chapter_count"] == 2
    assert kwargs["payload"]["output_path"] == str(out)
    assert kwargs["payload"]["title"] == "Test Title"


def test_tts_edge_synthesize_emits_mp3_synthesized_event(tmp_path, monkeypatch):
    """``tts_edge.synthesize`` emits a ``mp3-synthesized`` ProgressEvent (when edge-tts present)."""
    pytest.importorskip("edge_tts")

    out = tmp_path / "out.mp3"
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    mock_emit = _install_ws_stub(monkeypatch)

    # Mock the async core so it reaches the post-synthesis emit code
    # path.  The real `_asynthesize` writes the cache file + copies to
    # `out` then emits; the minimal mock does the same with fake bytes.
    fake_mp3 = b"\xff\xfb\x90\x00" * 16

    async def _fake(text, voice, output, cache_dir=None):
        # Match the real path: write a fake cache file + copy to output.
        import publishing_epub_tts.tts_edge as _mod
        cached = _mod._cache_path(_mod._cache_key(text, voice), cache_dir)
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(fake_mp3)
        output.write_bytes(cached.read_bytes())
        # Then exercise the real emit code so the test exercises it.
        await _mod_original_asynthesize(text, voice, output, cache_dir=cache_dir)
        return output

    import publishing_epub_tts.tts_edge as _mod
    _mod_original_asynthesize = _mod._asynthesize
    with mock.patch("publishing_epub_tts.tts_edge._asynthesize", _fake):
        tts_edge.synthesize("hello world", "zh-CN-XiaoxiaoNeural", out,
                            cache_dir=cache_dir)

    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "mp3-synthesized"
    assert kwargs["payload"]["voice"] == "zh-CN-XiaoxiaoNeural"
    assert kwargs["payload"]["backend"] == "edge"


def test_tts_elevenlabs_synthesize_emits_mp3_synthesized_event(tmp_path, monkeypatch):
    """``tts_elevenlabs.synthesize`` emits a ``mp3-synthesized`` ProgressEvent."""
    import httpx

    fake_mp3 = b"\xff\xfb\x90\x00" * 16  # pretend MP3 frames

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=fake_mp3)

    transport = httpx.MockTransport(handler)
    out = tmp_path / "out.mp3"
    mock_emit = _install_ws_stub(monkeypatch)

    # Patch httpx.Client so the request goes through our MockTransport.
    real_client_init = httpx.Client.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = transport
        real_client_init(self, *args, **kwargs)

    with mock.patch.object(httpx.Client, "__init__", patched_init):
        tts_elevenlabs.synthesize(
            "hello world",
            "21m00Tcm4TlvDq8ikWAM",
            api_key="test-key",
            output=out,
        )

    assert mock_emit.call_count == 1
    args, kwargs = mock_emit.call_args
    assert args[0] == "mp3-synthesized"
    assert kwargs["payload"]["voice_id"] == "21m00Tcm4TlvDq8ikWAM"
    assert kwargs["payload"]["backend"] == "elevenlabs"
    assert kwargs["payload"]["cache_hit"] is False
