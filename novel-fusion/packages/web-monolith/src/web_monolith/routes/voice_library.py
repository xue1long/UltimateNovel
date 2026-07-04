"""Voice library marketplace routes (V2.4 task Q).

Five endpoints mounted under ``/voice-library``:

* ``GET    /voice-library/voices``              — list voices (filtered)
* ``POST   /voice-library/voices``              — register a voice (cloned or catalogue)
* ``GET    /voice-library/voices/{voice_id}``   — fetch one voice + sample URLs
* ``DELETE /voice-library/voices/{voice_id}``   — delete a voice (admin only)
* ``POST   /voice-library/voices/{voice_id}/preview`` — synthesise a short preview

The route layer is intentionally thin: it translates HTTP ↔
:class:`VoiceLibrary` rows and delegates quota enforcement to
:class:`web_monolith.auth.quotas.QuotaChecker`.  Per the V2.4 spec:

* Voice samples MUST live under ``~/.novel-fusion/voice_samples/``
  (NOT bundled).
* ElevenLabs API key is read at runtime from
  ``ELEVENLABS_API_KEY`` env var, never persisted.
* Azure credentials come from ``AZURE_SPEECH_KEY`` + ``AZURE_SPEECH_REGION``.

Tenant scoping
--------------
Every voice may carry an optional ``tenant_id``.  The marketplace
read path (``GET /voices``) returns voices whose ``tenant_id`` is
``NULL`` (catalogue voices) OR matches the caller's tenant.  V2.4-P
will add the tenancy middleware that injects ``tenant_id`` from the
request; until that lands the caller can pass ``?tenant_id=...`` for
explicit scoping.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..auth.quotas import (
    QuotaChecker,
    QuotaConfig,
    QuotaExceededError,
)
from ..deps import get_quota_checker, get_voice_library
from ..ws import emit_publishing_event

_log_path = Path(tempfile.gettempdir()) / "voice_library_route.log"


router = APIRouter(prefix="/voice-library", tags=["voice-library"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class _VLModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VoiceSample(_VLModel):
    path: str = Field(..., min_length=1, max_length=4096)
    size_bytes: int = Field(..., ge=0)


class VoiceResponse(_VLModel):
    voice_id: str
    name: str
    provider: str
    language: str | None = None
    gender: str | None = None
    created_at: str
    sample_count: int = 0
    sample_paths: list[str] = Field(default_factory=list)
    sample_urls: list[str] = Field(default_factory=list)
    tenant_id: str | None = None


class VoiceListResponse(_VLModel):
    voices: list[VoiceResponse]
    total: int


class VoiceRegisterRequest(_VLModel):
    name: str = Field(..., min_length=1, max_length=256)
    provider: str = Field(..., pattern="^(edge|azure|elevenlabs)$")
    voice_id: str | None = Field(default=None, max_length=256)
    language: str | None = Field(default=None, max_length=16)
    gender: str | None = Field(default=None, pattern="^(male|female|neutral)$")
    tenant_id: str | None = Field(default=None, max_length=128)
    sample_paths: list[str] = Field(default_factory=list)
    # ElevenLabs-specific
    elevenlabs_api_key: str | None = Field(default=None, max_length=512)
    # Azure-specific
    azure_api_key: str | None = Field(default=None, max_length=512)
    azure_region: str | None = Field(default=None, max_length=32)


class VoicePreviewRequest(_VLModel):
    text: str | None = Field(default=None, max_length=4000)
    style: str | None = Field(default=None, max_length=64)


class VoicePreviewResponse(_VLModel):
    voice_id: str
    provider: str
    text_chars: int
    output_path: str
    cache_hit: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _record_to_response(record, request: Request) -> VoiceResponse:
    """Render a :class:`VoiceRecord` as the marketplace response DTO."""
    sample_urls: list[str] = []
    base = str(request.base_url).rstrip("/")
    for p in (record.sample_paths or []):
        # Encode the path under the static URL so the SPA can stream it.
        sample_urls.append(f"{base}/voice-library/samples/{record.voice_id}/{Path(p).name}")
    return VoiceResponse(
        voice_id=record.voice_id,
        name=record.name,
        provider=record.provider,
        language=record.language,
        gender=record.gender,
        created_at=record.created_at,
        sample_count=record.sample_count,
        sample_paths=list(record.sample_paths or []),
        sample_urls=sample_urls,
        tenant_id=record.tenant_id,
    )


def _require_admin(request: Request) -> str:
    """Return the caller id when they have ADMIN role; else 403.

    Reads the same headers / query params the V2.1-J auth middleware
    sets so the route stays testable without a full SAML stack.
    """
    roles_raw = request.headers.get("X-User-Roles") or request.query_params.get(
        "as_roles", ""
    )
    roles = {r.strip().upper() for r in roles_raw.split(",") if r.strip()}
    user_id = request.headers.get("X-User-Id") or request.query_params.get(
        "as_user", "anonymous"
    )
    if "ADMIN" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ADMIN role required for this voice-library operation",
        )
    return user_id


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/voices",
    response_model=VoiceListResponse,
    status_code=status.HTTP_200_OK,
)
def list_voices(
    request: Request,
    provider: str | None = Query(None, pattern="^(edge|azure|elevenlabs)$"),
    language: str | None = Query(None, max_length=16),
    tenant_id: str | None = Query(None, max_length=128),
    library: Any = Depends(get_voice_library),
) -> VoiceListResponse:
    """List voices (optionally filtered by provider / language / tenant)."""
    records = library.list_voices(
        provider=provider,
        language=language,
        tenant_id=tenant_id,
    )
    return VoiceListResponse(
        voices=[_record_to_response(r, request) for r in records],
        total=len(records),
    )


@router.post(
    "/voices",
    response_model=VoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_voice(
    payload: VoiceRegisterRequest,
    request: Request,
    library: Any = Depends(get_voice_library),
    quota_checker: QuotaChecker = Depends(get_quota_checker),
) -> VoiceResponse:
    """Register a new voice (cloned or uploaded).

    When ``provider == 'elevenlabs'`` and ``elevenlabs_api_key`` is
    supplied, the route invokes ``tts_elevenlabs.clone_voice`` to
    upload the local ``sample_paths`` and receive the ElevenLabs
    voice_id.  When ``provider == 'azure'`` and an API key is
    supplied, the route uses the Azure catalogue directly (Azure has
    no first-party clone endpoint as of writing).

    Quota enforcement: the tenant's ``max_cloned_voices_per_tenant``
    is checked before any upload happens so a denial never costs an
    ElevenLabs API call.
    """
    tenant_id = payload.tenant_id or "default"

    # Quota gate — only enforce for cloned voices (provider != edge).
    if payload.provider in {"azure", "elevenlabs"}:
        try:
            quota_checker.check_and_consume(
                project_id=tenant_id,
                action="max_cloned_voices_per_tenant",
                amount=1,
                actor_id=_require_admin(request) if payload.tenant_id else "anonymous",
            )
        except QuotaExceededError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=exc.to_http(),
            ) from exc

    # Resolve the actual voice_id.
    voice_id = payload.voice_id or f"voice-{payload.provider}-{payload.name.lower().replace(' ', '-')}"
    sample_paths = [str(Path(p).resolve()) for p in (payload.sample_paths or [])]

    # ElevenLabs-specific: actually upload to ElevenLabs.
    if payload.provider == "elevenlabs" and payload.elevenlabs_api_key and sample_paths:
        from publishing_epub_tts import tts_elevenlabs_clone_voice
        cloned_id = tts_elevenlabs_clone_voice(
            name=payload.name,
            audio_samples=[Path(p) for p in sample_paths],
            api_key=payload.elevenlabs_api_key,
        )
        voice_id = cloned_id

    record = library.register_voice(
        _voice_record_from_payload(voice_id, payload, sample_paths)
    )

    try:
        emit_publishing_event(
            "voice-registered",
            project_id="*",
            chapter_id="*",
            payload={
                "voice_id": record.voice_id,
                "provider": record.provider,
                "tenant_id": record.tenant_id,
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return _record_to_response(record, request)


@router.get(
    "/voices/{voice_id}",
    response_model=VoiceResponse,
    status_code=status.HTTP_200_OK,
)
def get_voice(
    voice_id: str,
    request: Request,
    library: Any = Depends(get_voice_library),
) -> VoiceResponse:
    """Fetch one voice by id."""
    record = library.get_voice(voice_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"voice not found: {voice_id}",
        )
    return _record_to_response(record, request)


@router.delete(
    "/voices/{voice_id}",
    status_code=status.HTTP_200_OK,
)
def delete_voice(
    voice_id: str,
    request: Request,
    library: Any = Depends(get_voice_library),
) -> dict[str, Any]:
    """Delete a voice (admin only)."""
    _require_admin(request)
    deleted = library.delete_voice(voice_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"voice not found: {voice_id}",
        )
    try:
        emit_publishing_event(
            "voice-deleted",
            project_id="*",
            chapter_id="*",
            payload={"voice_id": voice_id},
        )
    except Exception:  # noqa: BLE001
        pass
    return {"voice_id": voice_id, "deleted": True}


@router.post(
    "/voices/{voice_id}/preview",
    response_model=VoicePreviewResponse,
    status_code=status.HTTP_200_OK,
)
def preview_voice(
    voice_id: str,
    payload: VoicePreviewRequest,
    library: Any = Depends(get_voice_library),
) -> VoicePreviewResponse:
    """Render a short preview of ``voice_id`` and return the output path.

    The text defaults to ``tts_azure.PREVIEW_DEFAULT_TEXT`` (≈100
    chars) when the caller doesn't supply one.  Azure and ElevenLabs
    paths both honour the caller's credentials via env vars.
    """
    record = library.get_voice(voice_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"voice not found: {voice_id}",
        )

    from publishing_epub_tts import (
        AzureMissingCredentialsError,
        tts_edge_synthesize_azure,
        tts_elevenlabs_synthesize,
        MissingApiKeyError,
    )
    from publishing_epub_tts.tts_azure import PREVIEW_DEFAULT_TEXT

    text = payload.text or PREVIEW_DEFAULT_TEXT
    if not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="preview text must be non-empty",
        )
    out_dir = Path.home() / ".novel-fusion" / "preview_cache"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{voice_id}.mp3"
    cache_hit = out_path.is_file() and out_path.stat().st_size > 0
    if not cache_hit:
        try:
            if record.provider == "azure":
                tts_edge_synthesize_azure(
                    text=text,
                    voice=record.voice_id if record.voice_id in _AZURE_VOICES else record.name,
                    output=out_path,
                )
            elif record.provider == "elevenlabs":
                api_key = os.environ.get("ELEVENLABS_API_KEY", "")
                if not api_key:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="ELEVENLABS_API_KEY env var is not set; cannot preview cloned voice",
                    )
                tts_elevenlabs_synthesize(
                    text=text,
                    voice_id=record.voice_id,
                    api_key=api_key,
                    output=out_path,
                )
            else:
                # Edge TTS — synthesise via the existing W6 entry point.
                from publishing_epub_tts import tts_edge_synthesize
                tts_edge_synthesize(
                    text=text,
                    voice=record.voice_id,
                    output=out_path,
                )
        except (AzureMissingCredentialsError, MissingApiKeyError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"preview synthesis failed: {exc}",
            ) from exc

    return VoicePreviewResponse(
        voice_id=voice_id,
        provider=record.provider,
        text_chars=len(text),
        output_path=str(out_path),
        cache_hit=cache_hit,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


_AZURE_VOICES: set[str] = set()


def _voice_record_from_payload(
    voice_id: str,
    payload: VoiceRegisterRequest,
    sample_paths: list[str],
):
    """Build a :class:`VoiceRecord` from the request payload."""
    from publishing_epub_tts import VoiceRecord

    return VoiceRecord(
        voice_id=voice_id,
        name=payload.name,
        provider=payload.provider,
        language=payload.language,
        gender=payload.gender,
        sample_count=len(sample_paths),
        sample_paths=sample_paths,
        tenant_id=payload.tenant_id,
    )


# Pre-fill the Azure voice set lazily so the preview dispatch table is
# correct without importing the heavy catalogue at module load time.
def _ensure_azure_voices_loaded() -> None:
    if _AZURE_VOICES:
        return
    from publishing_epub_tts import AZURE_VOICE_CATALOGUE
    _AZURE_VOICES.update(AZURE_VOICE_CATALOGUE.keys())


_ensure_azure_voices_loaded()


__all__ = ["router"]