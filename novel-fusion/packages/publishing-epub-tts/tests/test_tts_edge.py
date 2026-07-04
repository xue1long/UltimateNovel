"""Edge TTS tests — V1.7 S3 W1 acceptance (≥2 PASS)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_epub_tts import VOICE_CATALOGUE  # noqa: E402
from publishing_epub_tts.tts_edge import (  # noqa: E402
    EdgeTtsNotInstalledError,
    synthesize,
)


def test_synthesize_raises_when_edge_tts_missing(tmp_path):
    """When ``edge_tts`` is not importable, synthesize() must raise the
    specific error (not generic ImportError, not silently None-return)."""
    import builtins

    saved = sys.modules.pop("edge_tts", None)
    real_import = builtins.__import__

    def _blocked(name, *args, **kwargs):
        if name == "edge_tts" or name.startswith("edge_tts."):
            raise ImportError(f"simulated missing edge_tts in test ({name})")
        return real_import(name, *args, **kwargs)

    builtins.__import__ = _blocked
    try:
        out = tmp_path / "out.mp3"
        with pytest.raises(EdgeTtsNotInstalledError):
            synthesize("hello world", "zh-CN-XiaoxiaoNeural", out)
    finally:
        builtins.__import__ = real_import
        if saved is not None:
            sys.modules["edge_tts"] = saved


def test_voice_catalogue_has_5_entries():
    """V1.7 #20 gate — the S3.2 stub catalogue ships exactly 5 voices."""
    assert len(VOICE_CATALOGUE) == 5, (
        f"VOICE_CATALOGUE must have 5 entries; got {len(VOICE_CATALOGUE)}: "
        f"{list(VOICE_CATALOGUE)}"
    )


def test_voice_catalogue_required_keys():
    """Each voice entry must expose display_name, gender, locale (S3.2)."""
    required = {"display_name", "gender", "locale"}
    for voice_id, meta in VOICE_CATALOGUE.items():
        assert isinstance(voice_id, str) and voice_id, f"bad voice_id: {voice_id!r}"
        assert isinstance(meta, dict), f"{voice_id}: meta must be dict"
        missing = required - set(meta.keys())
        assert not missing, f"{voice_id} missing keys: {missing}"


def test_voice_catalogue_locales_and_genders_are_diverse():
    """The 5 voices must cover zh / en / ja and both genders (S3.2 diversity)."""
    locales = {v["locale"] for v in VOICE_CATALOGUE.values()}
    genders = {v["gender"] for v in VOICE_CATALOGUE.values()}
    assert {"zh-CN", "en-US", "ja-JP"} <= locales, (
        f"Expected zh-CN, en-US, ja-JP in locales; got {locales}"
    )
    assert {"male", "female"} <= genders, (
        f"Expected male + female voices; got {genders}"
    )


def test_main_entry_accepts_cli_args(monkeypatch, tmp_path, capsys):
    """``main(['--text', '...', '--voice', '...', '--output', '...'])``
    must reach the synthesize() call (which then raises either the
    missing-import error OR NotImplementedError in W1).  This proves the
    argparse wiring works without SystemExit(2)."""
    from publishing_epub_tts import tts_edge

    out = tmp_path / "out.mp3"

    # The W1 body raises NotImplementedError when edge_tts IS installed,
    # or EdgeTtsNotInstalledError when it ISN'T.  Either way, argparse
    # must NOT have rejected the args (which would surface as SystemExit(2)).
    try:
        rc = tts_edge.main([
            "--text", "hello",
            "--voice", "zh-CN-XiaoxiaoNeural",
            "--output", str(out),
        ])
    except SystemExit as e:
        # SystemExit(2) == argparse usage error; SystemExit(0) is fine.
        assert e.code != 2, f"argparse rejected valid args: {e.code}"
    except (NotImplementedError, EdgeTtsNotInstalledError):
        # Expected in W1 — either path means argparse accepted the args.
        pass
    else:
        # rc == 0 only if W6+ body is implemented; harmless on W7+ runs.
        assert rc == 0
