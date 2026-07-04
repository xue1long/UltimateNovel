"""W6 real-impl tests for Edge TTS (V1.7 S3 W6).

These tests exercise the *real* :func:`publishing_epub_tts.tts_edge.synthesize`
implementation including:

* the chapter-hash cache (cache hit → no second network call)
* the :func:`synthesize_batch` bulk helper

Edge TTS makes real WebSocket calls to ``wss://api.dingtalkie.com``; the
CI runner in this repository cannot reach that endpoint, so the tests
**monkey-patch** :class:`edge_tts.Communicate` to record calls and write
fake MP3 bytes.  No real network is touched.

W6 acceptance gates covered:
  * ``tts_cache_hits_on_repeat`` — second call returns same hash, no re-download
  * ``tts_batch_synthesizes_n_files`` — synthesize_batch writes one MP3 per text
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

# edge_tts is a hard dep in W6+; if not present skip the module cleanly.
pytest.importorskip("edge_tts", reason="W6 needs edge_tts installed")

import edge_tts  # noqa: E402  (after importorskip)

from publishing_epub_tts import tts_edge  # noqa: E402
from publishing_epub_tts.tts_edge import (  # noqa: E402
    synthesize,
    synthesize_batch,
    _cache_key,
    _default_cache_dir,
)


class _FakeComm:
    """Stand-in for :class:`edge_tts.Communicate` that writes a fake MP3."""

    instances: list["_FakeComm"] = []
    save_call_count: int = 0

    def __init__(self, text: str, voice: str) -> None:
        self.text = text
        self.voice = voice
        _FakeComm.instances.append(self)

    async def save(self, path: str) -> None:
        _FakeComm.save_call_count += 1
        # Write a non-empty placeholder MP3 (ID3 header + padding).
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00FAKE_MP3_" + self.text.encode("utf-8"))


@pytest.fixture(autouse=True)
def _patch_edge_communicate(monkeypatch, tmp_path):
    """Replace ``edge_tts.Communicate`` with the recording fake; clear between tests."""
    _FakeComm.instances.clear()
    _FakeComm.save_call_count = 0
    monkeypatch.setattr(edge_tts, "Communicate", _FakeComm)
    # Use a per-test cache dir so we never pollute ~/.novel-fusion.
    monkeypatch.setattr(tts_edge, "_default_cache_dir", lambda: tmp_path / "cache")
    return _FakeComm


def test_tts_cache_key_is_voice_and_text_dependent():
    """Same text + same voice → same key; different voice → different key."""
    k1 = _cache_key("hello", "zh-CN-XiaoxiaoNeural")
    k2 = _cache_key("hello", "zh-CN-XiaoxiaoNeural")
    k3 = _cache_key("hello", "en-US-JennyNeural")
    assert k1 == k2, "identical inputs must produce identical cache keys"
    assert k1 != k3, "different voices must produce different cache keys"
    assert len(k1) == 32, "MD5 hex digest is 32 chars"


def test_tts_synthesize_writes_mp3(tmp_path, _patch_edge_communicate):
    """A real synthesize() call must write a non-empty MP3 at output."""
    out = tmp_path / "chapter1.mp3"
    result = synthesize("你好世界", "zh-CN-XiaoxiaoNeural", out)

    assert result == out
    assert out.is_file()
    assert out.stat().st_size > 0
    assert _patch_edge_communicate.save_call_count == 1, (
        "first call must hit edge_tts.Communicate.save exactly once"
    )
    # The cache file should also be created under the per-test cache dir.
    cache_dir = tts_edge._default_cache_dir()
    cached = list(cache_dir.glob("*.mp3"))
    assert len(cached) == 1, f"cache should hold 1 MP3; got {cached!r}"


def test_tts_cache_hits_on_repeat(tmp_path, _patch_edge_communicate):
    """Second synthesize() of identical (text, voice) must NOT re-fetch."""
    out_a = tmp_path / "a.mp3"
    out_b = tmp_path / "b.mp3"

    synthesize("你好世界", "zh-CN-XiaoxiaoNeural", out_a)
    first_call_count = _patch_edge_communicate.save_call_count
    assert first_call_count == 1, "first call: 1 edge_tts save"

    synthesize("你好世界", "zh-CN-XiaoxiaoNeural", out_b)
    second_call_count = _patch_edge_communicate.save_call_count
    assert second_call_count == 1, (
        f"second identical call must hit cache, not re-fetch; "
        f"save_call_count went {first_call_count} -> {second_call_count}"
    )

    # Both outputs must be byte-identical (cache hit copies bytes).
    assert out_a.read_bytes() == out_b.read_bytes(), (
        "cache hit should copy identical bytes to the second output"
    )


def test_tts_cache_miss_on_different_text(tmp_path, _patch_edge_communicate):
    """Different text → different cache key → must re-fetch."""
    synthesize("你好", "zh-CN-XiaoxiaoNeural", tmp_path / "a.mp3")
    synthesize("世界", "zh-CN-XiaoxiaoNeural", tmp_path / "b.mp3")
    assert _patch_edge_communicate.save_call_count == 2, (
        "distinct text strings must trigger two separate edge_tts saves"
    )


def test_tts_cache_miss_on_different_voice(tmp_path, _patch_edge_communicate):
    """Different voice → different cache key → must re-fetch."""
    synthesize("hello", "zh-CN-XiaoxiaoNeural", tmp_path / "a.mp3")
    synthesize("hello", "en-US-JennyNeural", tmp_path / "b.mp3")
    assert _patch_edge_communicate.save_call_count == 2


def test_tts_batch_synthesizes_n_files(tmp_path, _patch_edge_communicate):
    """synthesize_batch must produce exactly N MP3 files for N input texts."""
    texts = [
        "Chapter 1 body...",
        "Chapter 2 body...",
        "Chapter 3 body...",
        "Chapter 4 body...",
    ]
    out_dir = tmp_path / "batch"
    paths = synthesize_batch(texts, "zh-CN-XiaoxiaoNeural", out_dir)

    assert len(paths) == len(texts)
    for p in paths:
        assert p.is_file(), f"batch output missing: {p}"
        assert p.stat().st_size > 0, f"batch output empty: {p}"
        assert p.suffix == ".mp3", f"batch output should be .mp3; got {p.suffix}"

    # Cache must hold 4 distinct entries (each chapter hashes differently).
    cache_dir = tts_edge._default_cache_dir()
    cached = list(cache_dir.glob("*.mp3"))
    assert len(cached) == len(texts), (
        f"batch should populate cache with 4 entries; got {len(cached)}: {cached!r}"
    )


def test_tts_batch_rejects_empty_texts(tmp_path):
    """``synthesize_batch([])`` must raise ValueError, not silently return []."""
    with pytest.raises(ValueError):
        synthesize_batch([], "zh-CN-XiaoxiaoNeural", tmp_path / "out")


def test_tts_synthesize_rejects_empty_text(tmp_path, _patch_edge_communicate):
    """``synthesize('', ...)`` must raise ValueError."""
    with pytest.raises(ValueError):
        synthesize("", "zh-CN-XiaoxiaoNeural", tmp_path / "out.mp3")


def test_tts_synthesize_rejects_empty_voice(tmp_path, _patch_edge_communicate):
    """``synthesize(..., '', ...)`` must raise ValueError."""
    with pytest.raises(ValueError):
        synthesize("hello", "  ", tmp_path / "out.mp3")


def test_tts_default_cache_dir_is_under_novel_fusion():
    """The default cache dir should land under ~/.novel-fusion/mp3_cache."""
    d = _default_cache_dir()
    assert d.name == "mp3_cache"
    assert ".novel-fusion" in str(d).replace("\\", "/"), (
        f"cache dir should live under ~/.novel-fusion; got {d}"
    )


def test_tts_synthesize_creates_parent_dirs(tmp_path, _patch_edge_communicate):
    """``synthesize(..., tmp/deep/out.mp3)`` must auto-create the parent dirs."""
    deep = tmp_path / "deep" / "nested" / "out.mp3"
    synthesize("hi", "zh-CN-XiaoxiaoNeural", deep)
    assert deep.is_file()
    assert deep.parent.is_dir()
