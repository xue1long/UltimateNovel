"""ElevenLabs TTS tests — V1.7 S3 W1 acceptance (≥2 PASS).

V1.7 #20 gate (HARD): ``MissingApiKeyError`` MUST be a subclass of
:class:`ValueError`, NOT generic :class:`Exception`.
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
    synthesize,
)


def test_missing_api_key_error_is_value_error_subclass():
    """V1.7 #20 gate — explicitly assert MissingApiKeyError ⊂ ValueError."""
    assert issubclass(MissingApiKeyError, ValueError), (
        "MissingApiKeyError MUST be a subclass of ValueError (V1.7 #20 gate), "
        "NOT a generic Exception."
    )
    # Negative assertion: must NOT be a plain Exception subclass only.
    # (ValueError IS an Exception, but the gate is about ValueError.)
    assert MissingApiKeyError is not ValueError, (
        "MissingApiKeyError should be a distinct subclass, not ValueError itself"
    )


def test_synthesize_raises_missing_api_key(tmp_path):
    """Empty api_key -> MissingApiKeyError (NOT generic Exception)."""
    out = tmp_path / "out.mp3"
    with pytest.raises(MissingApiKeyError) as ei:
        synthesize("hello", "voice_id_123", "", out)
    assert isinstance(ei.value, ValueError), (
        "Raised exception must be a ValueError (caller catches ValueError, "
        "not bare Exception) — V1.7 #20 acceptance gate."
    )

    # Also accept None and whitespace as missing.
    with pytest.raises(MissingApiKeyError):
        synthesize("hello", "voice_id_123", None, out)  # type: ignore[arg-type]
    with pytest.raises(MissingApiKeyError):
        synthesize("hello", "voice_id_123", "   ", out)


def test_synthesize_with_api_key_calls_httpx_post(tmp_path, monkeypatch):
    """With a valid api_key, synthesize() must issue an httpx POST to the
    ElevenLabs /v1/text-to-speech/{voice_id} endpoint.  We stub the
    network with httpx.MockTransport so no real HTTP happens.

    W6 contract: any implementation MUST POST to the right URL with the
    right headers (xi-api-key) and write the audio bytes to ``output``.
    """
    captured: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content
        return httpx.Response(200, content=b"FAKE_MP3_BYTES")

    transport = httpx.MockTransport(_handler)

    # Patch httpx.Client so the W7 body uses the MockTransport-backed
    # client.  We support both the bare ``httpx.Client(...)`` form
    # (W6+) and the ``httpx.stream(...)`` shortcut (legacy/typing-only).
    real_client = httpx.Client

    def _patched_client(*args, **kwargs):
        kwargs.setdefault("transport", transport)
        kwargs.setdefault("timeout", 60.0)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _patched_client)

    out = tmp_path / "out.mp3"
    try:
        synthesize("hello", "voice_id_123", "xi-test-key", out)
    except Exception as e:
        pytest.fail(
            f"synthesize() raised unexpected exception: {type(e).__name__}: {e}"
        )
    finally:
        monkeypatch.setattr(httpx, "Client", real_client)

    # The HTTP shape: POST to /v1/text-to-speech/{voice_id} with xi-api-key.
    assert captured.get("method") == "POST", (
        f"expected POST, got {captured.get('method')!r}"
    )
    assert captured["url"].startswith(ELEVENLABS_BASE_URL), (
        f"URL must start with {ELEVENLABS_BASE_URL}; got {captured['url']!r}"
    )
    assert "/v1/text-to-speech/voice_id_123" in captured["url"], (
        f"URL must contain /v1/text-to-speech/{{voice_id}}; got {captured['url']!r}"
    )
    assert captured["headers"].get("xi-api-key") == "xi-test-key", (
        f"xi-api-key header must be set; got headers={captured['headers']!r}"
    )
    # And the output file should be writable from the response bytes.
    assert out.exists(), "synthesize() must write the output MP3"
    assert out.read_bytes() == b"FAKE_MP3_BYTES", (
        f"output bytes mismatch; got {out.read_bytes()!r}"
    )


def test_synthesize_accepts_api_key_without_raising_value_error(tmp_path):
    """With a valid key, synthesize() must NOT raise MissingApiKeyError
    (V1.7 #20 gate means this only fires when key is empty)."""
    out = tmp_path / "out.mp3"
    # Patch httpx.Client so this is hermetic (no real network).
    import httpx as _httpx
    real_client = _httpx.Client

    def _patched_client(*args, **kwargs):
        kwargs.setdefault("transport", _httpx.MockTransport(
            lambda r: _httpx.Response(200, content=b"OK")
        ))
        return real_client(*args, **kwargs)

    _httpx.Client = _patched_client
    try:
        synthesize("hello", "voice_id_123", "xi-test-key", out)
    except MissingApiKeyError:
        pytest.fail(
            "synthesize() raised MissingApiKeyError with a valid key — "
            "V1.7 #20 gate means this should ONLY fire when key is empty."
        )
    except ValueError as e:
        pytest.fail(f"synthesize() raised unexpected ValueError: {e}")
    finally:
        _httpx.Client = real_client
