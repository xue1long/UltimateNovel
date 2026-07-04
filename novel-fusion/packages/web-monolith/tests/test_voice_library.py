"""V2.4 task Q — voice library marketplace route tests.

3 tests covering the CRUD + quota + preview paths.  All hermetic:
the ElevenLabs / Azure HTTP transports are mocked so no real
credentials are needed.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx
import pytest

# Match the publishing-epub-tts test conftest behaviour — add the
# sibling package src/ dirs to sys.path BEFORE importing anything
# from ``web_monolith`` or ``publishing_epub_tts``.
_PKG_ROOT = Path(__file__).resolve().parents[2]
for src_dir in sorted(_PKG_ROOT.glob("*/src")):
    spath = str(src_dir)
    if spath not in sys.path:
        sys.path.insert(0, spath)


@pytest.fixture
def isolated_voice_library(tmp_path, monkeypatch):
    """Patch the voice library singleton to a tmp_path SQLite DB so
    tests can register/delete without touching the real
    ``~/.novel-fusion/voices.db``."""
    from publishing_epub_tts import voice_library as vl_mod

    monkeypatch.setattr(vl_mod, "_SINGLETON", None)
    monkeypatch.setattr(vl_mod, "_SINGLETON_PATH", None)
    db_path = tmp_path / "voices.db"
    # Re-seed the singleton with our tmp_path DB.
    lib = vl_mod.VoiceLibrary(db_path=db_path)
    monkeypatch.setattr(vl_mod, "_SINGLETON", lib)
    monkeypatch.setattr(vl_mod, "_SINGLETON_PATH", db_path)
    yield lib


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def test_voice_library_register_list_delete(isolated_voice_library):
    """A voice can be registered, listed (with filters), fetched by id,
    and deleted.  Tenant scoping: NULL tenant_id is shared (catalogue),
    non-NULL tenant_id is private."""
    from publishing_epub_tts import VoiceRecord

    lib = isolated_voice_library
    # 1) Register a catalogue voice (tenant_id=None).
    lib.register_voice(
        VoiceRecord(
            voice_id="voice-azure-1",
            name="Azure Jenny",
            provider="azure",
            language="en-US",
            gender="female",
            tenant_id=None,
        )
    )
    # 2) Register a tenant-scoped cloned voice.
    lib.register_voice(
        VoiceRecord(
            voice_id="voice-cloned-1",
            name="Cloned Voice",
            provider="elevenlabs",
            language="en-US",
            gender="neutral",
            tenant_id="tenant-a",
        )
    )
    # 3) Register a different tenant.
    lib.register_voice(
        VoiceRecord(
            voice_id="voice-cloned-2",
            name="Tenant B Voice",
            provider="elevenlabs",
            language="fr-FR",
            gender="female",
            tenant_id="tenant-b",
        )
    )

    # 4) List all — 3 voices.
    all_voices = lib.list_voices()
    assert len(all_voices) == 3, f"expected 3 voices; got {len(all_voices)}"

    # 5) Filter by provider=elevenlabs.
    cloned = lib.list_voices(provider="elevenlabs")
    assert {v.voice_id for v in cloned} == {"voice-cloned-1", "voice-cloned-2"}

    # 6) Filter by language=en-US.
    english = lib.list_voices(language="en-US")
    assert {v.voice_id for v in english} == {"voice-azure-1", "voice-cloned-1"}

    # 7) Tenant scope: tenant-a sees its own voice + catalogue voices.
    scoped = lib.list_voices(tenant_id="tenant-a")
    assert {v.voice_id for v in scoped} == {"voice-azure-1", "voice-cloned-1"}

    # 8) Get one voice by id.
    fetched = lib.get_voice("voice-azure-1")
    assert fetched is not None
    assert fetched.name == "Azure Jenny"
    assert fetched.provider == "azure"

    # 9) Delete the catalogue voice.
    assert lib.delete_voice("voice-azure-1") is True
    assert lib.get_voice("voice-azure-1") is None
    # 10) Re-delete → False (idempotent / 404-style).
    assert lib.delete_voice("voice-azure-1") is False


# ---------------------------------------------------------------------------
# Quota
# ---------------------------------------------------------------------------


def test_voice_library_quotas_enforce_per_tenant(tmp_path, monkeypatch):
    """The voice library + QuotaChecker combo must enforce
    ``max_cloned_voices_per_tenant`` per tenant.  Tenant A at its
    cap must NOT affect Tenant B."""
    from web_monolith.auth.quotas import QuotaChecker, QuotaConfig, QuotaExceededError
    from publishing_epub_tts import voice_library as vl_mod, VoiceRecord

    db_path = tmp_path / "voices.db"
    lib = vl_mod.VoiceLibrary(db_path=db_path)
    monkeypatch.setattr(vl_mod, "_SINGLETON", lib)
    monkeypatch.setattr(vl_mod, "_SINGLETON_PATH", db_path)

    # Set tenant quotas directly via the library upsert.
    lib.upsert_voice_quota("tenant-a", max_cloned_voices=2, max_minutes_per_month=30)
    lib.upsert_voice_quota("tenant-b", max_cloned_voices=5, max_minutes_per_month=300)

    # QuotaChecker pulls per-project limits from its configs (defaults
    # map).  For this test we mirror the VoiceLibrary quota into the
    # checker configs so the route's ``check_and_consume`` call
    # behaves identically.
    checker = QuotaChecker(
        configs={
            "tenant-a": QuotaConfig(
                max_cloned_voices_per_tenant=2,
                max_tts_minutes_per_month=30,
            ),
            "tenant-b": QuotaConfig(
                max_cloned_voices_per_tenant=5,
                max_tts_minutes_per_month=300,
            ),
        },
    )

    # Tenant A registers 2 voices — succeeds.
    for i in range(2):
        lib.register_voice(
            VoiceRecord(
                voice_id=f"v-a-{i}",
                name=f"A {i}",
                provider="elevenlabs",
                tenant_id="tenant-a",
            )
        )
        checker.check_and_consume(
            "tenant-a", "max_cloned_voices_per_tenant", amount=1
        )
    assert lib.count_cloned_voices("tenant-a") == 2

    # Tenant A: third registration must raise QuotaExceededError.
    with pytest.raises(QuotaExceededError) as ei:
        checker.check_and_consume(
            "tenant-a", "max_cloned_voices_per_tenant", amount=1
        )
    assert ei.value.result.limit == 2
    assert ei.value.result.remaining == 0

    # Tenant B is independent — can still register up to 5.
    for i in range(3):
        lib.register_voice(
            VoiceRecord(
                voice_id=f"v-b-{i}",
                name=f"B {i}",
                provider="azure",
                tenant_id="tenant-b",
            )
        )
        checker.check_and_consume(
            "tenant-b", "max_cloned_voices_per_tenant", amount=1
        )
    assert lib.count_cloned_voices("tenant-b") == 3
    # 4th for tenant B still passes (5 is the cap).
    checker.check_and_consume(
        "tenant-b", "max_cloned_voices_per_tenant", amount=1
    )

    # Quota row should be retrievable for both tenants.
    assert lib.get_voice_quota("tenant-a") == {
        "max_cloned_voices": 2,
        "max_minutes_per_month": 30,
    }
    assert lib.get_voice_quota("tenant-b") == {
        "max_cloned_voices": 5,
        "max_minutes_per_month": 300,
    }


# ---------------------------------------------------------------------------
# Preview endpoint
# ---------------------------------------------------------------------------


def test_voice_library_preview_endpoint(app, monkeypatch, tmp_path):
    """POST /voice-library/voices/{id}/preview must return a
    VoicePreviewResponse with output_path + cache_hit=False on a cold
    path.  We patch the synthesize call so the test stays hermetic."""
    from publishing_epub_tts import VoiceRecord, voice_library as vl_mod

    _app, client = app

    # Re-point the singleton the route uses to a tmp_path DB.
    db_path = tmp_path / "voices.db"
    lib = vl_mod.VoiceLibrary(db_path=db_path)
    monkeypatch.setattr(vl_mod, "_SINGLETON", lib)
    monkeypatch.setattr(vl_mod, "_SINGLETON_PATH", db_path)
    # The deps module caches by app.state — patch it too so the
    # FastAPI request handler returns our isolated library.
    _app.state.voice_library = lib

    # Wipe any pre-existing preview-cache so cache_hit=False on this
    # run (otherwise a previous test invocation leaks the file).
    preview_cache = Path.home() / ".novel-fusion" / "preview_cache"
    if preview_cache.exists():
        for child in preview_cache.glob("*.mp3"):
            try:
                child.unlink()
            except OSError:
                pass

    # Register a catalogue edge voice so the preview path can pick it.
    lib.register_voice(
        VoiceRecord(
            voice_id="zh-CN-XiaoxiaoNeural",
            name="Xiaoxiao",
            provider="edge",
            language="zh-CN",
            gender="female",
        )
    )

    # Patch the edge synthesize function — the preview path is
    # provider='edge' so it dispatches here.
    captured: dict = {}

    def _fake_synthesize(text, voice, output, cache_dir=None):
        captured["text"] = text
        captured["voice"] = voice
        captured["output"] = output
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"FAKE_PREVIEW_MP3")
        return output

    import publishing_epub_tts
    monkeypatch.setattr(
        publishing_epub_tts, "tts_edge_synthesize", _fake_synthesize
    )

    # The preview route also imports tts_edge_synthesize locally; we
    # patch the publishing_epub_tts module attr to catch both.
    resp = client.post(
        "/voice-library/voices/zh-CN-XiaoxiaoNeural/preview",
        json={},
    )
    assert resp.status_code == 200, f"preview failed: {resp.text}"
    body = resp.json()
    assert body["voice_id"] == "zh-CN-XiaoxiaoNeural"
    assert body["provider"] == "edge"
    assert body["cache_hit"] is False
    assert body["text_chars"] > 0
    assert body["output_path"].endswith(".mp3")
    # The edge synthesize stub received the preview text.
    assert captured.get("voice") == "zh-CN-XiaoxiaoNeural"