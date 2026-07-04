"""V2.5 task 2 — MOS prediction model tests (5 tests).

Hermetic: no real MP3 decoding required.  ``pydub`` is imported via
``pytest.importorskip``-style guards inside ``mos_model`` so the
tests pass on minimal installs.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))


def test_extract_features_returns_5_fields(tmp_path):
    """``extract_features`` always returns a QualityFeatures with the
    five documented fields populated (even when pydub is unavailable)."""
    from publishing_epub_tts.quality.mos_model import (
        QualityFeatures,
        extract_features,
    )

    fake_mp3 = tmp_path / "fake.mp3"
    fake_mp3.write_bytes(b"\x00" * 1024)
    features = extract_features(fake_mp3, expected_text="hello world this is a test")
    assert isinstance(features, QualityFeatures)
    for name in (
        "signal_to_noise_ratio_db",
        "spectral_flatness",
        "pitch_variance_hz",
        "silence_ratio_pct",
        "duration_consistency_pct",
    ):
        assert hasattr(features, name), f"missing field {name!r}"
        val = getattr(features, name)
        assert isinstance(val, float), f"{name} must be float, got {type(val).__name__}"
        assert math.isfinite(val), f"{name} must be finite, got {val}"


def test_predict_mos_perfect_audio_returns_5():
    """An ideal feature vector (clean, tonal, stable) scores near 5.0."""
    from publishing_epub_tts.quality.mos_model import (
        QualityFeatures,
        predict_mos,
    )

    features = QualityFeatures(
        signal_to_noise_ratio_db=50.0,  # > 40 dB target
        spectral_flatness=0.30,         # exactly on target
        pitch_variance_hz=15.0,         # below 20 Hz target
        silence_ratio_pct=3.0,          # below 5% target
        duration_consistency_pct=0.0,   # perfect drift
    )
    mos = predict_mos(features)
    assert 4.0 <= mos <= 5.0, f"perfect audio must score 4-5; got {mos}"
    # No penalties → exactly the intercept.
    assert mos == pytest.approx(4.5, abs=0.01), (
        f"perfect audio must score at the intercept 4.5; got {mos}"
    )


def test_predict_mos_noisy_audio_returns_lower():
    """An audio clip with very low SNR scores below the perfect-audio
    baseline — proving the noise penalty fires."""
    from publishing_epub_tts.quality.mos_model import (
        QualityFeatures,
        predict_mos,
    )

    clean = QualityFeatures(
        signal_to_noise_ratio_db=45.0,
        spectral_flatness=0.30,
        pitch_variance_hz=15.0,
        silence_ratio_pct=3.0,
        duration_consistency_pct=0.0,
    )
    noisy = QualityFeatures(
        signal_to_noise_ratio_db=10.0,  # way below the 40 dB target
        spectral_flatness=0.30,
        pitch_variance_hz=15.0,
        silence_ratio_pct=3.0,
        duration_consistency_pct=0.0,
    )
    clean_mos = predict_mos(clean)
    noisy_mos = predict_mos(noisy)
    assert noisy_mos < clean_mos, (
        f"noisy MOS ({noisy_mos}) must be < clean MOS ({clean_mos})"
    )
    # The penalty is 30 dB × 0.04 = 1.2 → noisy ≈ 3.3.
    assert noisy_mos == pytest.approx(3.3, abs=0.01)


def test_predict_mos_silence_heavy_returns_lower():
    """Excessive silence (long pauses) drives the MOS score down."""
    from publishing_epub_tts.quality.mos_model import (
        QualityFeatures,
        predict_mos,
    )

    normal = QualityFeatures(
        signal_to_noise_ratio_db=45.0,
        spectral_flatness=0.30,
        pitch_variance_hz=15.0,
        silence_ratio_pct=4.0,  # just below target
        duration_consistency_pct=0.0,
    )
    silence_heavy = QualityFeatures(
        signal_to_noise_ratio_db=45.0,
        spectral_flatness=0.30,
        pitch_variance_hz=15.0,
        silence_ratio_pct=70.0,  # way above target
        duration_consistency_pct=0.0,
    )
    normal_mos = predict_mos(normal)
    heavy_mos = predict_mos(silence_heavy)
    assert heavy_mos < normal_mos, (
        f"silence-heavy MOS ({heavy_mos}) must be < normal MOS ({normal_mos})"
    )
    # Penalty = (70 - 5) × 0.015 = 0.975 → ~3.5
    assert 3.0 <= heavy_mos <= 3.8, (
        f"silence-heavy MOS should be ≈ 3.5; got {heavy_mos}"
    )


def test_predict_mos_consistent_pure_python_fallback():
    """The prediction function is pure Python — same input must always
    produce the same output, no random noise.  This guards the
    fallback path (numpy/scipy are absent in CI) from regressions."""
    from publishing_epub_tts.quality.mos_model import (
        QualityFeatures,
        predict_mos,
    )

    features = QualityFeatures(
        signal_to_noise_ratio_db=37.5,
        spectral_flatness=0.42,
        pitch_variance_hz=28.0,
        silence_ratio_pct=12.0,
        duration_consistency_pct=3.0,
    )
    scores = [predict_mos(features) for _ in range(5)]
    assert len(set(scores)) == 1, f"predict_mos must be deterministic; got {scores}"
    mos = scores[0]
    # Bounds: must sit in [1.0, 5.0] no matter what.
    assert 1.0 <= mos <= 5.0, f"MOS must be in [1, 5]; got {mos}"
    # Sanity: middling features should score near 4.0 (interior of scale).
    assert 3.0 <= mos <= 4.8, f"middling audio should score ~4.0; got {mos}"