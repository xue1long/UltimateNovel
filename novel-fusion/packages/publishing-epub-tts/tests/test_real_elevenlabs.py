"""W7 real-impl tests for ElevenLabs TTS (V1.7 S3 W7).

These tests exercise the *real* :func:`publishing_epub_tts.tts_elevenlabs.synthesize`
and :func:`list_voices` implementations.  All HTTP calls go through
``httpx.MockTransport`` — no real network is touched.

W7 acceptance gates covered:
  * ``tts_elevenlabs_renders_mp3`` — POST + chunked audio download
  * ``list_voices_returns_voice_list`` — GET /v1/voices shape
  * defensive error contracts (V1.7 #20 gate: MissingApiKeyError ⊂ ValueError)
"""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_epub_tts.tts_elevenlabs import (  # noqa: E402
    ELEVENLABS_BASE_URL,
    MissingApiKeyError,
    list_voices,
    synthesize,
)


@pytest.fixture
def mock_httpx(monkeypatch):
    """Patch :class:`httpx.Client` so any HTTP call goes through a
    MockTransport.  Yields a ``(make_handler, captured)`` pair where
    ``make_handler(payload, status)`` returns a ``MockTransport``
    whose requests are recorded in ``captured``.
    """
    captured: list[httpx.Request] = []

    def _make_handler(payload: bytes, status: int = 200):
        def _handle(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(status, content=payload)

        return httpx.MockTransport(_handle), captured

    # No global monkey-patch of httpx.Client here — tests apply their
    # own per-call patches by re-binding httpx.Client to a lambda that
    # uses the MockTransport.  Keeping the surface tiny reduces the
    # risk of accidentally hitting the real network.
    return _make_handler, captured


def test_tts_elevenlabs_renders_mp3(tmp_path, mock_httpx):
    """synthesize() must POST to the right URL and stream MP3 bytes to disk."""
    make_handler, captured = mock_httpx
    transport, _ = make_handler(b"FAKE_MP3_BYTES_FROM_ELEVENLABS")
    real_client = httpx.Client
    httpx.Client = lambda *a, **kw: real_client(transport=transport, **kw)
    try:
        out = tmp_path / "eleven_out.mp3"
        result = synthesize(
            "hello", "21m00Tcm4TlvDq8ikWAM", "xi-test-key", out
        )
    finally:
        httpx.Client = real_client

    assert result == out
    assert out.is_file()
    assert out.read_bytes() == b"FAKE_MP3_BYTES_FROM_ELEVENLABS"
    assert len(captured) == 1, "exactly one HTTP request expected"
    req = captured[0]
    assert req.method == "POST"
    assert str(req.url).startswith(ELEVENLABS_BASE_URL)
    assert req.url.path.endswith("/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM")
    assert req.headers.get("xi-api-key") == "xi-test-key"
    # Body should contain the text + model_id.
    body = req.content.decode("utf-8")
    assert "hello" in body
    assert "eleven_monolingual_v1" in body


def test_list_voices_returns_voice_list(mock_httpx):
    """list_voices() must GET /v1/voices and return the voices array."""
    make_handler, captured = mock_httpx
    payload = b'{"voices": [{"voice_id": "v1", "name": "Rachel"}, {"voice_id": "v2", "name": "Domi"}]}'
    transport, _ = make_handler(payload)
    real_client = httpx.Client
    httpx.Client = lambda *a, **kw: real_client(transport=transport, **kw)
    try:
        voices = list_voices("xi-test-key")
    finally:
        httpx.Client = real_client

    assert isinstance(voices, list)
    assert len(voices) == 2
    assert voices[0]["voice_id"] == "v1"
    assert voices[1]["name"] == "Domi"
    assert len(captured) == 1
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/v1/voices"
    assert captured[0].headers.get("xi-api-key") == "xi-test-key"


def test_list_voices_handles_missing_voices_key(mock_httpx):
    """If the API returns a body without ``voices``, list_voices() must
    return an empty list (not raise KeyError)."""
    make_handler, _ = mock_httpx
    transport, _ = make_handler(b'{"unexpected": "shape"}')
    real_client = httpx.Client
    httpx.Client = lambda *a, **kw: real_client(transport=transport, **kw)
    try:
        voices = list_voices("xi-test-key")
    finally:
        httpx.Client = real_client
    assert voices == []


def test_synthesize_missing_key_raises_value_error_subclass(tmp_path):
    """V1.7 #20 gate — empty key → MissingApiKeyError ⊂ ValueError."""
    out = tmp_path / "out.mp3"
    with pytest.raises(MissingApiKeyError) as ei:
        synthesize("hello", "v1", "", out)
    assert isinstance(ei.value, ValueError)


def test_synthesize_rejects_empty_text(tmp_path, mock_httpx):
    """Empty text must raise ValueError, NOT MissingApiKeyError."""
    out = tmp_path / "out.mp3"
    with pytest.raises(ValueError) as ei:
        synthesize("", "v1", "xi-test-key", out)
    assert not isinstance(ei.value, MissingApiKeyError), (
        "empty-text is a separate ValueError, not a missing-key error"
    )


def test_synthesize_rejects_empty_voice_id(tmp_path, mock_httpx):
    """Empty voice_id must raise ValueError."""
    out = tmp_path / "out.mp3"
    with pytest.raises(ValueError):
        synthesize("hello", "  ", "xi-test-key", out)


def test_synthesize_propagates_http_status_error(tmp_path, mock_httpx):
    """A 401 from the API must surface as ``httpx.HTTPStatusError``."""
    make_handler, _ = mock_httpx
    transport, _ = make_handler(b"unauthorized", status=401)
    real_client = httpx.Client
    httpx.Client = lambda *a, **kw: real_client(transport=transport, **kw)
    try:
        with pytest.raises(httpx.HTTPStatusError):
            synthesize("hello", "v1", "xi-test-key", tmp_path / "out.mp3")
    finally:
        httpx.Client = real_client
