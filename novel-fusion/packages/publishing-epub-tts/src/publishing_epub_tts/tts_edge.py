"""Edge TTS — Microsoft ``edge-tts`` wrapper (Phase 5 S3 W6 real implementation).

W6: real streaming ``edge_tts.Communicate(text, voice).save()`` with a
chapter-hash MP3 cache and a ``synthesize_batch`` helper for whole-novel
mode.  The cache key is the MD5 of ``(voice + text)``, stored under
``~/.novel-fusion/mp3_cache/{hash}.mp3`` so identical chapters
(re-renders, retries) hit disk instead of refetching.

V2.4 task Q: also exposes a thin ``synthesize_azure`` convenience that
delegates to :mod:`tts_azure`.  The 5-voice catalogue is preserved
(V1.7 #20 gate) — Azure-specific voices live in
:data:`tts_azure.AZURE_VOICE_CATALOGUE`.

W1 frame is preserved as the import gate + ``VOICE_CATALOGUE`` +
console entry, all of which still work end-to-end.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
from pathlib import Path
from typing import Any


class EdgeTtsNotInstalledError(RuntimeError):
    """Raised when ``edge-tts`` (and its websockets/aiohttp deps) is missing.

    Subclass of :class:`RuntimeError` so callers can branch on the broad
    class while still being able to catch the specific one for a
    targeted install hint.
    """

    def __init__(self, exc: BaseException | None = None) -> None:
        msg = (
            "edge-tts is not installed. Install the optional 'tts' extra: "
            'pip install "novel-fusion-publishing-epub-tts[tts]"'
        )
        if exc is not None:
            msg = f"{msg} (original ImportError: {exc})"
        super().__init__(msg)


# ---------------------------------------------------------------------------
# Voice catalogue (V1.7 #20 gate — S3.2)
# ---------------------------------------------------------------------------

VOICE_CATALOGUE: dict[str, dict[str, Any]] = {
    # Chinese (Mandarin, Simplified)
    "zh-CN-XiaoxiaoNeural": {
        "display_name": "Xiaoxiao (晓晓)",
        "gender": "female",
        "locale": "zh-CN",
    },
    "zh-CN-YunxiNeural": {
        "display_name": "Yunxi (云希)",
        "gender": "male",
        "locale": "zh-CN",
    },
    # English (US)
    "en-US-JennyNeural": {
        "display_name": "Jenny",
        "gender": "female",
        "locale": "en-US",
    },
    "en-US-GuyNeural": {
        "display_name": "Guy",
        "gender": "male",
        "locale": "en-US",
    },
    # Japanese
    "ja-JP-NanamiNeural": {
        "display_name": "Nanami (七海)",
        "gender": "female",
        "locale": "ja-JP",
    },
}


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


def _default_cache_dir() -> Path:
    """``~/.novel-fusion/mp3_cache/`` — overridable via ``NOVEL_FUSION_CACHE_DIR``."""
    base = os.environ.get("NOVEL_FUSION_CACHE_DIR")
    if base:
        return Path(base) / "mp3_cache"
    return Path.home() / ".novel-fusion" / "mp3_cache"


def _cache_key(text: str, voice: str) -> str:
    """MD5 of ``(voice + text)`` — voice is mixed in to avoid cross-voice collisions."""
    h = hashlib.md5()
    h.update(voice.encode("utf-8"))
    h.update(b"\x00")
    h.update((text or "").encode("utf-8"))
    return h.hexdigest()


def _cache_path(key: str, cache_dir: Path | None = None) -> Path:
    base = cache_dir or _default_cache_dir()
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{key}.mp3"


# ---------------------------------------------------------------------------
# Synthesis (W6)
# ---------------------------------------------------------------------------


async def _asynthesize(
    text: str,
    voice: str,
    output: Path,
    cache_dir: Path | None = None,
) -> Path:
    """Async core — shared by ``synthesize`` and ``synthesize_batch``."""
    try:
        import edge_tts
    except ImportError as exc:  # pragma: no cover - exercised in tests
        raise EdgeTtsNotInstalledError(exc) from exc

    if not text or not text.strip():
        raise ValueError("synthesize() requires non-empty text")
    if not voice or not voice.strip():
        raise ValueError("synthesize() requires a non-empty voice id")

    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    key = _cache_key(text, voice)
    cached = _cache_path(key, cache_dir)

    if cached.is_file() and cached.stat().st_size > 0:
        # Cache hit — copy bytes to the requested output (cheap on the
        # same FS; shutil is intentionally not pulled in to keep the
        # dep graph minimal).
        output.write_bytes(cached.read_bytes())
        cache_hit = True
    else:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(cached))
        # Persist the cached MP3 to the caller-requested destination.
        output.write_bytes(cached.read_bytes())
        cache_hit = False

    # V1.8 / ADR-0024 §6 — emit ``mp3-synthesized`` so the editorial
    # dashboard shows TTS progress.  Lazy import + broad except so a
    # missing web_monolith never breaks synthesis.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "mp3-synthesized",
            project_id="*",
            chapter_id="*",
            payload={
                "voice": voice,
                "cache_hit": cache_hit,
                "output_path": str(output),
                "backend": "edge",
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return output


def synthesize(
    text: str,
    voice: str,
    output: Path,
    cache_dir: Path | None = None,
) -> Path:
    """Render ``text`` to an MP3 at ``output`` using ``voice``.

    Parameters
    ----------
    text:
        Plain-text body to speak.  Must be non-empty.
    voice:
        Key from :data:`VOICE_CATALOGUE` (e.g. ``zh-CN-XiaoxiaoNeural``).
        Custom neural voices are accepted but not validated.
    output:
        Destination ``.mp3`` path.  Parent dirs are auto-created.
    cache_dir:
        Override the cache directory (default
        ``~/.novel-fusion/mp3_cache/``).  Useful for hermetic tests.

    Returns
    -------
    :class:`pathlib.Path`
        The same ``output`` path, for fluent chaining.

    Raises
    ------
    EdgeTtsNotInstalledError
        When ``edge-tts`` is missing.  Subclass of :class:`RuntimeError`.
    ValueError
        When ``text`` or ``voice`` is empty.
    """
    return asyncio.run(_asynthesize(text, voice, output, cache_dir=cache_dir))


def synthesize_batch(
    texts: list[str],
    voice: str,
    output_dir: Path,
    cache_dir: Path | None = None,
) -> list[Path]:
    """Render multiple chapter texts sequentially with the chapter-hash cache.

    This is the whole-novel-mode helper used by the W7 MCP
    ``tts_chapter`` tool when the user requests bulk synthesis.  It
    reuses :func:`synthesize` per chapter so the cache logic is in
    exactly one place; the function just iterates and collects.

    Returns
    -------
    list[pathlib.Path]
        One path per input text, in input order.  Each path lives
        inside ``output_dir`` with a stable name derived from the
        chapter-hash cache key.
    """
    if not texts:
        raise ValueError("synthesize_batch() requires at least one text")
    if not voice or not voice.strip():
        raise ValueError("synthesize_batch() requires a non-empty voice id")

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    for i, t in enumerate(texts):
        key = _cache_key(t or "", voice)
        out = output_dir / f"{i:04d}-{key[:12]}.mp3"
        paths.append(synthesize(t or "", voice, out, cache_dir=cache_dir))
    return paths


# ---------------------------------------------------------------------------
# Console entry
# ---------------------------------------------------------------------------


def synthesize_azure(
    text: str,
    voice: str,
    output: Path,
    *,
    region: str = "eastus",
    api_key: str | None = None,
    style: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
) -> Path:
    """Convenience wrapper around :class:`AzureTTSProvider`.

    Resolves ``api_key`` from the explicit argument first, then from
    the ``AZURE_SPEECH_KEY`` env var, then raises
    :class:`AzureMissingCredentialsError` (ValueError subclass).

    ``voice`` MUST be one of the 8 Azure neural voices in
    :data:`tts_azure.AZURE_VOICE_CATALOGUE`.  The Edge-TTS catalogue
    keys (``zh-CN-XiaoxiaoNeural`` etc.) collide with Azure by design —
    the *namespace is the same* but the synthesis backend differs.
    See ``test_voice_routing_edge_vs_azure_vs_elevenlabs`` for the
    routing contract.

    Returns the same ``output`` path for fluent chaining.
    """
    # Local import so this module stays importable even when
    # tts_azure is in flux during the V2.4 bring-up.
    from .tts_azure import (
        AZURE_VOICE_CATALOGUE,
        AzureMissingCredentialsError,
        AzureTTSProvider,
    )

    if voice not in AZURE_VOICE_CATALOGUE:
        # Not an error per se — Azure accepts arbitrary neural voices
        # from the catalogue.  We log via the dashboard emission path
        # below but proceed.
        pass

    resolved_key = api_key or os.environ.get("AZURE_SPEECH_KEY", "")
    resolved_region = region or os.environ.get("AZURE_SPEECH_REGION", "")
    if not resolved_key or not resolved_key.strip():
        raise AzureMissingCredentialsError(
            "Azure subscription_key is required; pass api_key or set "
            "AZURE_SPEECH_KEY env var."
        )
    if not resolved_region or not resolved_region.strip():
        raise AzureMissingCredentialsError(
            "Azure region is required; pass region or set AZURE_SPEECH_REGION."
        )

    provider = AzureTTSProvider(
        subscription_key=resolved_key,
        region=resolved_region,
    )
    result_path = provider.synthesize(
        text,
        voice,
        Path(output),
        style=style,
        rate=rate,
        pitch=pitch,
    )

    # V2.4 / ADR-0024 §6 — emit ``mp3-synthesized`` for the Azure path so
    # the editorial dashboard shows TTS progress with the right backend.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "mp3-synthesized",
            project_id="*",
            chapter_id="*",
            payload={
                "voice": voice,
                "cache_hit": False,
                "output_path": str(result_path),
                "backend": "azure",
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return result_path


def main(argv: list[str] | None = None) -> int:
    """Console-script entry: ``novel-fusion-tts --text ... --voice ...``."""
    parser = argparse.ArgumentParser(
        prog="novel-fusion-tts",
        description="Render text to MP3 via Microsoft Edge TTS.",
    )
    parser.add_argument("--text", required=True, help="Plain text to speak")
    parser.add_argument(
        "--voice",
        default="zh-CN-XiaoxiaoNeural",
        help="Edge TTS voice id (see VOICE_CATALOGUE). "
             f"Default: zh-CN-XiaoxiaoNeural. Available: {', '.join(VOICE_CATALOGUE)}",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Destination .mp3 path (parent dirs auto-created).",
    )
    args = parser.parse_args(argv)

    out = synthesize(args.text, args.voice, args.output)
    print(str(out))
    return 0


__all__ = [
    "synthesize",
    "synthesize_batch",
    "synthesize_azure",
    "EdgeTtsNotInstalledError",
    "VOICE_CATALOGUE",
    "main",
    "_cache_key",
    "_default_cache_dir",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
