"""Azure Speech TTS — Microsoft Azure Cognitive Services (V2.4 task Q).

Auth is via ``Ocp-Apim-Subscription-Key`` + region.  The short-lived
*access token* is fetched from
``https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken`` and
cached for 12 hours (the maximum Azure TTL before the token must be
re-issued — Azure docs recommend refreshing every 9 minutes for hot
paths, but 12h is the documented hard ceiling).

The streaming synthesis endpoint is
``https://{region}.tts.speech.microsoft.com/cognitiveservices/v1`` —
the request body is SSML, the response body is MP3 bytes.  The V2.4
test suite replaces both endpoints with ``httpx.MockTransport`` so no
real Azure account is needed to exercise the code path.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

import httpx


# Public REST bases — exposed so tests can monkeypatch them.
TOKEN_BASE = "https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"
SYNTH_BASE = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"

# 12 hours — matches Azure's documented hard ceiling.  The cache lookup
# compares ``token.fetched_at + TTL_SECS <= now`` to decide whether to
# fetch a fresh token.
TOKEN_TTL_SECS = 12 * 60 * 60

# Audio output formats — Azure names them via the
# ``X-Microsoft-OutputFormat`` header.  The V2.4 default is
# ``audio-24khz-96kbitrate-mono-mp3`` (matches Edge TTS bitrate for
# parity with the rest of the catalogue).
DEFAULT_OUTPUT_FORMAT = "audio-24khz-96kbitrate-mono-mp3"


class AzureTtsError(RuntimeError):
    """Raised when the Azure TTS provider cannot complete synthesis.

    Subclass of :class:`RuntimeError` so callers can branch on the broad
    class while still distinguishing the Azure-specific failure from
    a missing-key error (which is a :class:`ValueError`).
    """


class AzureMissingCredentialsError(ValueError):
    """Raised when Azure credentials (``subscription_key``/``region``) are
    missing or empty.  Subclass of :class:`ValueError` to mirror the
    V1.7 ``MissingApiKeyError`` convention.

    Mirrors the V1.7 #20 gate by being a ValueError subclass — callers
    that ``except ValueError`` continue to catch both bad args AND
    missing credentials.
    """

    def __init__(
        self, message: str = "Azure subscription_key/region are missing or empty"
    ) -> None:
        super().__init__(message)


# ---------------------------------------------------------------------------
# Token cache
# ---------------------------------------------------------------------------


@dataclass
class _CachedToken:
    token: str
    region: str
    fetched_at: float
    ttl_secs: int = TOKEN_TTL_SECS

    def is_fresh(self, now: float | None = None) -> bool:
        now = now if now is not None else time.monotonic()
        return (now - self.fetched_at) < self.ttl_secs


# ---------------------------------------------------------------------------
# Voice catalogue (V2.4 task Q — 8 Azure neural voices)
# ---------------------------------------------------------------------------


AZURE_VOICE_CATALOGUE: dict[str, dict[str, Any]] = {
    "en-US-JennyNeural": {
        "display_name": "Jenny",
        "gender": "female",
        "locale": "en-US",
        "styles": ["cheerful", "sad", "excited", "friendly", "terrified"],
    },
    "en-US-GuyNeural": {
        "display_name": "Guy",
        "gender": "male",
        "locale": "en-US",
        "styles": ["newscast", "angry", "cheerful", "sad"],
    },
    "zh-CN-XiaoxiaoNeural": {
        "display_name": "Xiaoxiao (晓晓)",
        "gender": "female",
        "locale": "zh-CN",
        "styles": ["cheerful", "sad", "angry", "affectionate", "gentle"],
    },
    "zh-CN-YunyangNeural": {
        "display_name": "Yunyang (云扬)",
        "gender": "male",
        "locale": "zh-CN",
        "styles": ["newscast", "embarrassed", "cheerful"],
    },
    "de-DE-KatjaNeural": {
        "display_name": "Katja",
        "gender": "female",
        "locale": "de-DE",
        "styles": [],
    },
    "fr-FR-DeniseNeural": {
        "display_name": "Denise",
        "gender": "female",
        "locale": "fr-FR",
        "styles": [],
    },
    "ja-JP-NanamiNeural": {
        "display_name": "Nanami (七海)",
        "gender": "female",
        "locale": "ja-JP",
        "styles": ["cheerful", "sad"],
    },
    "es-ES-ElviraNeural": {
        "display_name": "Elvira",
        "gender": "female",
        "locale": "es-ES",
        "styles": [],
    },
}


# Default sample text used by the marketplace preview endpoint when
# the caller doesn't supply one.
PREVIEW_DEFAULT_TEXT = (
    "Hello — this is a preview of the voice you selected. "
    "If this sample sounds natural to you, register the voice "
    "for use in your novel."
)


# ---------------------------------------------------------------------------
# SSML builder
# ---------------------------------------------------------------------------


def _escape_xml(text: str) -> str:
    """Escape the 5 SSML metacharacters."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_ssml(
    text: str,
    voice: str,
    *,
    style: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
    locale: str | None = None,
) -> str:
    """Build a minimal SSML envelope for one Azure voice.

    Optional ``style``/``rate``/``pitch`` are injected as
    ``mstts:express-as`` attributes; voices without style support
    (e.g. ``de-DE-KatjaNeural``) drop the attribute silently so the
    request still parses.
    """
    if not text or not text.strip():
        raise ValueError("build_ssml() requires non-empty text")
    if not voice or not voice.strip():
        raise ValueError("build_ssml() requires a non-empty voice id")

    # Locale inference: catalogue entry first, fallback to the
    # first 5 chars of the voice id (``xx-XX``).
    meta = AZURE_VOICE_CATALOGUE.get(voice)
    if locale is None:
        locale = meta["locale"] if meta else voice[:5]

    safe_text = _escape_xml(text)
    express_attrs: list[str] = []
    if style and meta and style in (meta.get("styles") or []):
        express_attrs.append(f'style="{_escape_xml(style)}"')
    elif style:
        # Voice doesn't support style — silently drop.  Documented.
        pass
    if rate:
        express_attrs.append(f'rate="{_escape_xml(rate)}"')
    if pitch:
        express_attrs.append(f'pitch="{_escape_xml(pitch)}"')

    inner = f'<voice name="{_escape_xml(voice)}">'
    if express_attrs:
        inner = f'<voice name="{_escape_xml(voice)}"><mstts:express-as {" ".join(express_attrs)}>'
        close_inner = "</mstts:express-as></voice>"
    else:
        close_inner = "</voice>"

    return (
        f'<speak version="1.0" '
        f'xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xmlns:mstts="http://www.w3.org/2001/mstts" '
        f'xml:lang="{_escape_xml(locale)}">{inner}{safe_text}{close_inner}</speak>'
    )


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


@dataclass
class AzureTTSProvider:
    """Token-based Azure Speech TTS provider (V2.4 task Q).

    Parameters
    ----------
    subscription_key:
        Azure Speech subscription key.  Empty/None triggers
        :class:`AzureMissingCredentialsError` on the next call.
    region:
        Azure region (e.g. ``"eastus"``).  Empty/None triggers
        :class:`AzureMissingCredentialsError` on the next call.
    transport:
        Optional ``httpx.BaseTransport`` (e.g. ``httpx.MockTransport``).
        Tests pass one in so no real network happens.
    clock:
        Optional ``callable -> float`` returning the current monotonic
        time.  Tests freeze time to assert the 12h cache behaviour.

    Notes
    -----
    The token cache is intentionally **process-local** and
    thread-safe.  The lock is a single ``RLock`` because token fetch
    and cache lookup happen on the same provider instance; we never
    acquire the lock recursively.
    """

    subscription_key: str = ""
    region: str = "eastus"
    transport: httpx.BaseTransport | None = None
    clock: Any = time.monotonic
    _token_cache: dict[str, _CachedToken] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    # -- token fetch -------------------------------------------------------

    def _validate_credentials(self) -> tuple[str, str]:
        """V1.7 #20-style gate — empty key/region raise a ValueError."""
        if (
            not self.subscription_key
            or not isinstance(self.subscription_key, str)
            or not self.subscription_key.strip()
        ):
            raise AzureMissingCredentialsError(
                "Azure subscription_key is required (got empty/whitespace). "
                "Set AZURE_SPEECH_KEY env var or pass it explicitly."
            )
        if (
            not self.region
            or not isinstance(self.region, str)
            or not self.region.strip()
        ):
            raise AzureMissingCredentialsError(
                "Azure region is required (got empty/whitespace). "
                "Set AZURE_SPEECH_REGION env var or pass it explicitly."
            )
        return self.subscription_key.strip(), self.region.strip()

    def get_token(self, *, force_refresh: bool = False) -> str:
        """Return a fresh token, hitting the cache when possible.

        ``force_refresh=True`` ignores the cache — useful when a 401
        comes back from the synthesis endpoint and we want to recover.
        """
        key, region = self._validate_credentials()
        cache_key = f"{region}:{hash(key) & 0xFFFFFFFF}"
        now = self.clock()
        with self._lock:
            cached = self._token_cache.get(cache_key)
            if cached and not force_refresh and cached.is_fresh(now):
                return cached.token

        # Fetch outside the lock so concurrent callers don't block on
        # a single token request.
        url = TOKEN_BASE.format(region=region)
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        client_kwargs: dict[str, Any] = {"timeout": 30.0}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport
        with httpx.Client(**client_kwargs) as client:
            resp = client.post(url, headers=headers, content=b"")
            if resp.status_code != 200:
                raise AzureTtsError(
                    f"Azure token fetch failed: HTTP {resp.status_code} "
                    f"{resp.text[:200]!r}"
                )
            token = resp.text.strip().strip('"')

        if not token:
            raise AzureTtsError(
                "Azure token fetch returned an empty token — check "
                "the subscription_key/region pair"
            )

        with self._lock:
            self._token_cache[cache_key] = _CachedToken(
                token=token,
                region=region,
                fetched_at=now,
            )
        return token

    def clear_token_cache(self) -> None:
        """Wipe the cache (test helper)."""
        with self._lock:
            self._token_cache.clear()

    # -- synthesis ---------------------------------------------------------

    def synthesize(
        self,
        text: str,
        voice: str,
        output: Path,
        *,
        style: str | None = None,
        rate: str | None = None,
        pitch: str | None = None,
        output_format: str = DEFAULT_OUTPUT_FORMAT,
        timeout: float = 60.0,
    ) -> Path:
        """Stream ``text`` as SSML → MP3 bytes at ``output``.

        Returns the same ``output`` path for fluent chaining.
        """
        if not text or not text.strip():
            raise ValueError("synthesize() requires non-empty text")
        if not voice or not voice.strip():
            raise ValueError("synthesize() requires a non-empty voice id")

        output = Path(output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)

        ssml = build_ssml(text, voice, style=style, rate=rate, pitch=pitch)
        _, region = self._validate_credentials()
        token = self.get_token()
        url = SYNTH_BASE.format(region=region)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": output_format,
            "User-Agent": "novel-fusion-publishing-epub-tts",
        }

        client_kwargs: dict[str, Any] = {"timeout": timeout}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport
        with httpx.Client(**client_kwargs) as client:
            resp = client.post(url, headers=headers, content=ssml.encode("utf-8"))
            if resp.status_code != 200:
                raise AzureTtsError(
                    f"Azure synthesis failed: HTTP {resp.status_code} "
                    f"{resp.text[:200]!r}"
                )
            output.write_bytes(resp.content)
        return output

    # -- catalogue helpers -------------------------------------------------

    @staticmethod
    def list_voices(
        provider_or_self: "AzureTTSProvider | None" = None,
    ) -> list[str]:
        """Return the Azure voice ids (in catalogue order)."""
        return list(AZURE_VOICE_CATALOGUE.keys())


__all__ = [
    "AZURE_VOICE_CATALOGUE",
    "AzureTTSProvider",
    "AzureTtsError",
    "AzureMissingCredentialsError",
    "build_ssml",
    "DEFAULT_OUTPUT_FORMAT",
    "PREVIEW_DEFAULT_TEXT",
    "SYNTH_BASE",
    "TOKEN_BASE",
    "TOKEN_TTL_SECS",
]