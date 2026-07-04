"""Mobile companion API (V2.3 task N).

Three endpoints that the Tauri 2 mobile companion shell
(``packages/tauri-shell/frontend/mobile/mobile.js``) calls:

* ``POST /mobile/api/v1/push-token``     — register an APNs / FCM token
* ``POST /mobile/api/v1/biometric-auth`` — challenge / response auth
* ``GET  /mobile/api/v1/chapters``      — delta sync for offline cache

The mobile shell reuses the V2.2 web-monolith REST surface (chapter
list, state, audit, RBAC); the three endpoints below are additive
and only carry the minimum wire-format needed for the iOS / Android
app shells.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_memory

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/mobile/api/v1", tags=["mobile"])


# --------------------------------------------------------------------------
# In-memory state for the mobile companion
# --------------------------------------------------------------------------

# Push token registry: {device_id -> {provider, token, topic, updated_at}}.
# The V2.2 web-monolith audit log records every mutation so a single
# source of truth is preserved. The in-memory map is a fast-path cache
# that survives process restarts when wired to a future SQLite-backed
# V2.3 store; for V2.3 it is intentionally minimal so the test suite
# can exercise it without external infra.

_TOKEN_REGISTRY: dict[str, dict[str, Any]] = {}
_TOKEN_LOCK = threading.Lock()


# Biometric challenges: {device_id -> {nonce, expires_at, signature_secret}}.
# The signature_secret is a per-device HMAC key generated at challenge
# issuance; the mobile shell signs the nonce with this key (in real
# builds via the Secure Enclave / Keystore). The reference verifier
# (`_default_signature_verifier`) accepts symmetric HMAC-SHA256 so the
# contract is testable on any host.

_CHALLENGES: dict[str, dict[str, Any]] = {}
_CHALLENGE_LOCK = threading.Lock()
DEFAULT_CHALLENGE_TTL_SECS = 60


def _now_epoch() -> int:
    """Current epoch seconds (test override hook)."""
    return int(time.time())


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------


class _MobileModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PushTokenRegisterRequest(_MobileModel):
    device_id: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(..., pattern="^(apns|fcm)$")
    token: str = Field(..., min_length=1, max_length=512)
    topic: str = Field(..., min_length=1, max_length=256)


class PushTokenRegisterResponse(_MobileModel):
    device_id: str
    provider: str
    token: str
    topic: str
    rotated_from: str | None = None
    registered_at: str


class BiometricChallengeRequest(_MobileModel):
    device_id: str = Field(..., min_length=1, max_length=128)


class BiometricChallengeResponse(_MobileModel):
    device_id: str
    challenge_nonce: str
    expires_at: int
    ttl_secs: int


class BiometricAuthRequest(_MobileModel):
    device_id: str = Field(..., min_length=1, max_length=128)
    challenge_nonce: str = Field(..., min_length=8, max_length=1024)
    signature: str = Field(..., min_length=8, max_length=2048)


class BiometricAuthResponse(_MobileModel):
    authenticated: bool
    device_id: str
    session_token: str | None = None
    reason: str | None = None


class ChapterDeltaEntry(_MobileModel):
    chapter_id: str
    title: str
    body_md: str
    updated_at: str


class ChapterDeltaResponse(_MobileModel):
    project_id: str
    since: str
    server_time: str
    chapters: list[ChapterDeltaEntry]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _sign(nonce: str, key: str) -> str:
    """HMAC-SHA256(nonce, key) → base64 (used by tests + dev verifier)."""
    digest = hmac.new(
        key.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def _default_signature_verifier(nonce: str, signature: str, key: str) -> bool:
    return hmac.compare_digest(_sign(nonce, key), signature)


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------


@router.post(
    "/push-token",
    response_model=PushTokenRegisterResponse,
    status_code=status.HTTP_200_OK,
)
def register_push_token(payload: PushTokenRegisterRequest) -> PushTokenRegisterResponse:
    """Register (or rotate) the device's APNs/FCM token.

    Returns the prior token if one was already registered, so the
    mobile shell can audit the rotation locally.
    """
    registered_at = datetime.now(timezone.utc).isoformat()
    with _TOKEN_LOCK:
        prior = _TOKEN_REGISTRY.get(payload.device_id)
        rotated_from = prior["token"] if prior else None
        _TOKEN_REGISTRY[payload.device_id] = {
            "provider": payload.provider,
            "token": payload.token,
            "topic": payload.topic,
            "updated_at": registered_at,
        }
    return PushTokenRegisterResponse(
        device_id=payload.device_id,
        provider=payload.provider,
        token=payload.token,
        topic=payload.topic,
        rotated_from=rotated_from,
        registered_at=registered_at,
    )


@router.post(
    "/biometric-auth/challenge",
    response_model=BiometricChallengeResponse,
    status_code=status.HTTP_200_OK,
)
def issue_biometric_challenge(
    payload: BiometricChallengeRequest,
) -> BiometricChallengeResponse:
    """Issue a fresh challenge nonce for ``device_id``.

    Stores the per-device signing key in-memory so the ``/biometric-auth``
    endpoint can verify the signature without an external HSM.
    """
    now = _now_epoch()
    nonce = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    key = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    expires_at = now + DEFAULT_CHALLENGE_TTL_SECS
    with _CHALLENGE_LOCK:
        _CHALLENGES[payload.device_id] = {
            "nonce": nonce,
            "expires_at": expires_at,
            "key": key,
        }
    return BiometricChallengeResponse(
        device_id=payload.device_id,
        challenge_nonce=nonce,
        expires_at=expires_at,
        ttl_secs=DEFAULT_CHALLENGE_TTL_SECS,
    )


@router.post(
    "/biometric-auth",
    response_model=BiometricAuthResponse,
    status_code=status.HTTP_200_OK,
)
def biometric_auth(payload: BiometricAuthRequest) -> BiometricAuthResponse:
    """Verify a challenge/response pair.

    Issues a synthetic ``nf-session-{device}-{ts}`` token on success;
    real builds wire this to the V2.2 ``/auth/sessions`` endpoint.
    """
    with _CHALLENGE_LOCK:
        challenge = _CHALLENGES.pop(payload.device_id, None)
    if not challenge:
        return BiometricAuthResponse(
            authenticated=False,
            device_id=payload.device_id,
            reason="no_outstanding_challenge",
        )
    now = _now_epoch()
    if now >= challenge["expires_at"]:
        return BiometricAuthResponse(
            authenticated=False,
            device_id=payload.device_id,
            reason="challenge_expired",
        )
    if payload.challenge_nonce != challenge["nonce"]:
        return BiometricAuthResponse(
            authenticated=False,
            device_id=payload.device_id,
            reason="challenge_nonce_mismatch",
        )
    if not _default_signature_verifier(
        challenge["nonce"], payload.signature, challenge["key"]
    ):
        return BiometricAuthResponse(
            authenticated=False,
            device_id=payload.device_id,
            reason="biometric_signature_mismatch",
        )
    session_token = (
        f"nf-session-{payload.device_id}-{int(time.time() * 1000)}"
    )
    return BiometricAuthResponse(
        authenticated=True,
        device_id=payload.device_id,
        session_token=session_token,
        reason=None,
    )


@router.get(
    "/chapters",
    response_model=ChapterDeltaResponse,
    status_code=status.HTTP_200_OK,
)
def chapter_delta_sync(
    project_id: str = Query(..., min_length=1),
    since: str = Query("1970-01-01T00:00:00+00:00", description="ISO-8601"),
    memory=Depends(get_memory),
    request: Request = None,  # type: ignore[assignment]
) -> ChapterDeltaResponse:
    """Delta sync — return chapters updated at-or-after ``since``.

    The mobile shell caches the returned chapters in IndexedDB and
    re-fetches on app foreground. V2.2's chapter store already
    carries `updated_at`, so the filter is a simple string compare
    against the ISO-8601 cursor.
    """
    # V2.3 uses memory.list_chapters() (returns dict rows). The
    # `updated_at` field is set on every upsert (see chapters.py).
    rows = memory.list_chapters(project_id) if hasattr(memory, "list_chapters") else []
    chapters: list[ChapterDeltaEntry] = []
    for row in rows:
        updated_at = (
            row.get("updated_at")
            or row.get("created_at")
            or datetime.now(timezone.utc).isoformat()
        )
        if isinstance(updated_at, str) and updated_at >= since:
            chapters.append(
                ChapterDeltaEntry(
                    chapter_id=row.get("chapter_id", "") or "",
                    title=row.get("title", "") or row.get("chapter_id", ""),
                    body_md=row.get("body_md", "") or "",
                    updated_at=str(updated_at),
                )
            )
    return ChapterDeltaResponse(
        project_id=project_id,
        since=since,
        server_time=datetime.now(timezone.utc).isoformat(),
        chapters=chapters,
    )


__all__ = [
    "router",
    "register_push_token",
    "issue_biometric_challenge",
    "biometric_auth",
    "chapter_delta_sync",
    "DEFAULT_CHALLENGE_TTL_SECS",
]
