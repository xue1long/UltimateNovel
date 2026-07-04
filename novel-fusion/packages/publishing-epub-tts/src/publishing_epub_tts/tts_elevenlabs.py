"""ElevenLabs TTS — premium neural voices (Phase 5 S3 W7 + V2.4 cloning).

W7: real streaming MP3 download via ``httpx.Client`` + voice-listing
helper.  V2.4 task Q adds ``clone_voice`` / ``list_cloned_voices`` /
``delete_voice`` so the voice library marketplace (V2.4 marketplace
feature) can register customer-trained voices.

The ``MissingApiKeyError`` gate is unchanged from W1 (still a
:class:`ValueError` subclass) and the ``ELEVENLABS_BASE_URL`` constant
is preserved so tests can monkey-patch the host.

V1.7 #20 acceptance gate (reused from S3 plan): when ``api_key`` is
empty/missing the function MUST raise :class:`MissingApiKeyError`, which
is a :class:`ValueError` subclass — NOT a generic :class:`Exception`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import httpx


class MissingApiKeyError(ValueError):
    """Raised when an ElevenLabs API call is made without ``api_key``.

    Subclass of :class:`ValueError` (NOT generic :class:`Exception`) per
    V1.7 #20 acceptance gate.  Callers can write::

        try:
            synthesize(...)
        except ValueError as e:
            ...  # catches both bad args AND missing key
    """

    def __init__(self, message: str = "ElevenLabs api_key is missing or empty") -> None:
        super().__init__(message)


# ElevenLabs public REST base.  Exposed as a module-level constant so
# tests can patch it instead of monkey-patching ``httpx.post``.
ELEVENLABS_BASE_URL = "https://api.elevenlabs.io"

# Default timeout for the streaming POST (matches the spec).
_DEFAULT_TIMEOUT = 60.0

# Default model id.  ``eleven_monolingual_v1`` is the safest cross-language
# model that works for the bulk of the 5 catalogue voices; the W8+ impl
# can pick a multilingual model per-voice.
_DEFAULT_MODEL_ID = "eleven_monolingual_v1"


def _validate_key(api_key: Any) -> str:
    """V1.7 #20 gate — raise ``MissingApiKeyError`` for falsy keys."""
    if not api_key or not isinstance(api_key, str) or not api_key.strip():
        raise MissingApiKeyError(
            "ElevenLabs api_key is required (got empty/whitespace). "
            "Set ELEVENLABS_API_KEY env var or pass api_key explicitly."
        )
    return api_key


def synthesize(
    text: str,
    voice_id: str,
    api_key: str,
    output: Path,
    model_id: str = _DEFAULT_MODEL_ID,
    timeout: float = _DEFAULT_TIMEOUT,
) -> Path:
    """POST ``text`` to ElevenLabs and stream the MP3 to ``output``.

    Parameters
    ----------
    text:
        Plain-text body to speak.  Must be non-empty.
    voice_id:
        ElevenLabs voice id (e.g. ``"21m00Tcm4TlvDq8ikWAM"`` for Rachel).
        NOT the same namespace as Edge TTS voice keys.
    api_key:
        ElevenLabs secret API key (``xi-...``).  Empty/None triggers
        :class:`MissingApiKeyError` (V1.7 #20 gate).
    output:
        Destination ``.mp3`` path.  Parent dirs are auto-created.
    model_id:
        ElevenLabs model id (default ``eleven_monolingual_v1``).
    timeout:
        Per-request timeout in seconds (default 60.0).

    Returns
    -------
    :class:`pathlib.Path`
        The same ``output`` path, for fluent chaining.

    Raises
    ------
    MissingApiKeyError
        Subclass of :class:`ValueError`.  Raised when ``api_key`` is
        falsy (empty string / None / whitespace-only).
    httpx.HTTPStatusError
        When the API returns a non-2xx.
    ValueError
        When ``text`` or ``voice_id`` is empty.
    """
    key = _validate_key(api_key)
    if not text or not text.strip():
        raise ValueError("synthesize() requires non-empty text")
    if not voice_id or not voice_id.strip():
        raise ValueError("synthesize() requires a non-empty voice_id")

    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    url = f"{ELEVENLABS_BASE_URL}/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    body = {"text": text, "model_id": model_id}

    # We use the sync client so the public function stays a plain
    # ``def`` (the existing W1 contract).  ``client.stream`` iterates
    # the response and writes to disk in chunks.
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", url, headers=headers, json=body) as resp:
            resp.raise_for_status()
            with output.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    if chunk:
                        fh.write(chunk)

    # V1.8 / ADR-0024 §6 — emit ``mp3-synthesized`` so the editorial
    # dashboard shows TTS progress.  ElevenLabs has no on-disk cache layer
    # so ``cache_hit`` is always False; included for shape parity with
    # :func:`tts_edge.synthesize`.  Lazy import + broad except so a
    # missing web_monolith never breaks synthesis.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "mp3-synthesized",
            project_id="*",
            chapter_id="*",
            payload={
                "voice_id": voice_id,
                "cache_hit": False,
                "output_path": str(output),
                "backend": "elevenlabs",
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return output


def list_voices(api_key: str, timeout: float = _DEFAULT_TIMEOUT) -> list[dict[str, Any]]:
    """Return the list of voices configured on the ElevenLabs account.

    Calls ``GET {ELEVENLABS_BASE_URL}/v1/voices`` and returns the
    ``voices`` array from the response body.  Each entry is a dict
    shaped like ``{"voice_id": "...", "name": "...", ...}``.

    Raises
    ------
    MissingApiKeyError
        Subclass of :class:`ValueError`.  Raised when ``api_key`` is
        falsy.
    httpx.HTTPStatusError
        When the API returns a non-2xx.
    """
    key = _validate_key(api_key)

    url = f"{ELEVENLABS_BASE_URL}/v1/voices"
    headers = {"xi-api-key": key, "Accept": "application/json"}

    with httpx.Client(timeout=timeout) as client:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    voices = data.get("voices") if isinstance(data, dict) else None
    if not isinstance(voices, list):
        return []
    return voices


# ---------------------------------------------------------------------------
# Voice cloning (V2.4 task Q)
# ---------------------------------------------------------------------------


def _mime_for_path(path: Path) -> str:
    """Best-effort mime guess from extension.  Defaults to ``audio/mpeg``."""
    ext = path.suffix.lower()
    return {
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
    }.get(ext, "audio/mpeg")


def clone_voice(
    name: str,
    audio_samples: list[Path],
    api_key: str,
    *,
    description: str = "",
    timeout: float = _DEFAULT_TIMEOUT,
) -> str:
    """Upload ``audio_samples`` to ElevenLabs and return the new ``voice_id``.

    Posts ``multipart/form-data`` to ``{ELEVENLABS_BASE_URL}/v1/voices/add``
    with the ``name`` field and one ``files[]`` entry per sample.

    V1.7 #20 gate — ``api_key`` MUST be non-empty (raises
    :class:`MissingApiKeyError`, a ValueError subclass, otherwise).

    ElevenLabs recommends 24kHz mono WAV samples ≥1 minute for the
    best clone quality; we accept any ``list[Path]`` and trust the
    caller to supply reasonable samples.
    """
    key = _validate_key(api_key)
    if not name or not name.strip():
        raise ValueError("clone_voice() requires non-empty name")
    if not audio_samples:
        raise ValueError("clone_voice() requires at least one audio sample")

    files_payload: list[tuple[str, tuple[str, bytes, str]]] = []
    for sample in audio_samples:
        sp = Path(sample)
        if not sp.is_file():
            raise FileNotFoundError(f"sample not found: {sp}")
        mime = _mime_for_path(sp)
        # httpx files API expects (filename, content, content_type).
        files_payload.append(
            ("files", (sp.name, sp.read_bytes(), mime))
        )

    data_payload: dict[str, str] = {"name": name.strip()}
    if description:
        data_payload["description"] = description

    url = f"{ELEVENLABS_BASE_URL}/v1/voices/add"
    headers = {"xi-api-key": key, "Accept": "application/json"}

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            url,
            headers=headers,
            data=data_payload,
            files=files_payload,
        )
        resp.raise_for_status()
        body = resp.json()

    voice_id = body.get("voice_id") if isinstance(body, dict) else None
    if not voice_id:
        # ElevenLabs occasionally returns the id nested deeper.
        if isinstance(body, dict) and isinstance(body.get("voice"), dict):
            voice_id = body["voice"].get("voice_id")
    if not voice_id:
        raise RuntimeError(
            f"ElevenLabs clone_voice response missing voice_id: {body!r}"
        )
    return str(voice_id)


def list_cloned_voices(
    api_key: str,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    """Return the user-owned cloned voices from ``GET /v1/voices``.

    Unlike :func:`list_voices`, this filters on ``category == 'cloned'``
    OR ``category == 'generated'`` (covers ElevenLabs' "Professional
    Voice Clone" plus the "Instant Voice Clone" namespaces).

    Pages are walked until the API returns an empty ``has_more`` flag
    (or we hit ``page_size`` * 10 pages as a safety cap).
    """
    key = _validate_key(api_key)

    headers = {"xi-api-key": key, "Accept": "application/json"}
    voices: list[dict[str, Any]] = []
    start_next: str | None = None
    safety_pages = 10
    for _ in range(safety_pages):
        params: dict[str, Any] = {"page_size": page_size}
        if start_next:
            params["start_next"] = start_next
        url = f"{ELEVENLABS_BASE_URL}/v1/voices"
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url, headers=headers, params=params)
            resp.raise_for_status()
            body = resp.json()
        page = body.get("voices") if isinstance(body, dict) else None
        if isinstance(page, list):
            voices.extend(v for v in page if isinstance(v, dict))
        # Pagination cursor
        has_more = body.get("has_more") if isinstance(body, dict) else None
        start_next = body.get("next_start") if isinstance(body, dict) else None
        if not has_more or not start_next:
            break

    cloned = [
        v
        for v in voices
        if v.get("category") in {"cloned", "generated"}
        or v.get("voice_type") in {"cloned", "generated"}
    ]
    return cloned


def delete_voice(
    voice_id: str,
    api_key: str,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
) -> bool:
    """Delete ``voice_id`` from the ElevenLabs account.

    Returns ``True`` on HTTP 2xx, ``False`` otherwise (we don't raise
    on a 404 because the marketplace UI uses that as a confirmation
    that the voice is gone).
    """
    key = _validate_key(api_key)
    if not voice_id or not voice_id.strip():
        raise ValueError("delete_voice() requires non-empty voice_id")

    url = f"{ELEVENLABS_BASE_URL}/v1/voices/{voice_id}"
    headers = {"xi-api-key": key, "Accept": "application/json"}
    with httpx.Client(timeout=timeout) as client:
        resp = client.delete(url, headers=headers)
    if 200 <= resp.status_code < 300:
        return True
    if resp.status_code == 404:
        return False
    # Anything else is a hard failure — bubble up so callers can
    # surface it to the operator.
    resp.raise_for_status()
    return False  # pragma: no cover


__all__ = [
    "synthesize",
    "list_voices",
    "clone_voice",
    "list_cloned_voices",
    "delete_voice",
    "MissingApiKeyError",
    "ELEVENLABS_BASE_URL",
    "_DEFAULT_MODEL_ID",
    "_DEFAULT_TIMEOUT",
]
