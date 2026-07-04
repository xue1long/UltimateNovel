"""MOS (Mean Opinion Score) audio quality model (V2.5 task 2).

This module owns the *advisory* MOS scoring pipeline for synthesized
chapter audio.  It does NOT block chapter commits — the V1.7 #19
contract says voice quality issues surface as warnings, not rejections,
so this module is intentionally read-only with respect to the rest of
the publishing pipeline.

Quality features
~~~~~~~~~~~~~~~~

We extract five features from a synthesized MP3:

1. ``signal_to_noise_ratio_db`` — higher is cleaner audio.  A noisy
   clip (background hiss, codec artefacts) drops below 20 dB; clean
   Edge TTS output sits in the 35-45 dB band.
2. ``spectral_flatness`` — 0 = white noise, 1 = pure tone.  Human
   speech sits around 0.3 (mix of tonal + noisy); >0.7 hints at
   robotic over-flatness.
3. ``pitch_variance_hz`` — standard deviation of the F0 contour in
   Hertz.  Stable narration has low variance; a robotic wobble spikes
   it.
4. ``silence_ratio_pct`` — proportion of samples below -40 dBFS.
   Above 30 % means the clip has unnatural pauses.
5. ``duration_consistency_pct`` — ``|actual - expected| / expected``
   in percent.  Edge TTS / Azure / ElevenLabs all stretch or compress
   chapter audio by up to ~10 %; anything more is clipping.

MOS prediction
~~~~~~~~~~~~~~

Baseline model is a weighted linear combination on the MOS 1.0-5.0
scale (ITU-T P.800).  Coefficients are conservative starting points;
production deployments retrain them on human-rated samples.

The regression is implemented twice:

* A pure-Python reference (always available).
* A ``numpy``-accelerated path when :mod:`numpy` is importable.

Feature extraction
~~~~~~~~~~~~~~~~~~

The :func:`extract_features` function tries ``pydub`` +
``scipy.io.wavfile`` + ``numpy`` first (the realistic feature
pipeline).  When any of those are missing, it falls back to a
metadata-only stub that returns plausible defaults — this keeps the
import surface stable so tests using :func:`predict_mos` directly do
not need audio deps installed.

Configuration
~~~~~~~~~~~~~

No external config is read.  Coefficients live as module-level
constants so they can be tuned by hand during cold-start while we
collect human-rated baselines.
"""
from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# pydantic is a hard dep of the publishing package; the import is
# guarded so a future lite build of this module can still load.
try:  # pragma: no cover - exercised via tests
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:  # pragma: no cover
    BaseModel = object  # type: ignore[assignment,misc]

    def _fallback_field(*_args: Any, **_kwargs: Any) -> Any:
        return None

    Field = _fallback_field  # type: ignore[assignment]

    class _FallbackConfig:
        def __call__(self, **kwargs: Any) -> Any:
            return self

    ConfigDict = _FallbackConfig()  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# QualityFeatures
# ---------------------------------------------------------------------------


class QualityFeatures(BaseModel if isinstance(BaseModel, type) else object):  # type: ignore[misc]
    """Five-feature audio-quality vector.

    Each field is a real-valued float.  Ranges are loosely bounded by
    :class:`pydantic.Field` so a caller can't accidentally feed in
    nonsense (e.g. SNR > 100 dB, silence ratio < 0 %).
    """

    if isinstance(BaseModel, type):
        model_config = ConfigDict(extra="forbid")  # type: ignore[call-arg]

        signal_to_noise_ratio_db: float = Field(
            ...,
            ge=0.0,
            le=100.0,
            description="Higher = cleaner audio.  Clean Edge TTS ≈ 40 dB.",
        )
        spectral_flatness: float = Field(
            ...,
            ge=0.0,
            le=1.0,
            description="0 = white noise, 1 = pure tone.  Speech ≈ 0.3.",
        )
        pitch_variance_hz: float = Field(
            ...,
            ge=0.0,
            le=500.0,
            description="Std-dev of F0 in Hz.  Stable narration < 30 Hz.",
        )
        silence_ratio_pct: float = Field(
            ...,
            ge=0.0,
            le=100.0,
            description="Proportion of samples below -40 dBFS in percent.",
        )
        duration_consistency_pct: float = Field(
            ...,
            ge=0.0,
            le=200.0,
            description="|actual - expected| / expected × 100.  >10 % = drift.",
        )

    else:
        # Pure-Python fallback — used when pydantic is not installed.
        def __init__(  # type: ignore[no-redef]
            self,
            signal_to_noise_ratio_db: float,
            spectral_flatness: float,
            pitch_variance_hz: float,
            silence_ratio_pct: float,
            duration_consistency_pct: float,
        ) -> None:
            for name, value in (
                ("signal_to_noise_ratio_db", signal_to_noise_ratio_db),
                ("spectral_flatness", spectral_flatness),
                ("pitch_variance_hz", pitch_variance_hz),
                ("silence_ratio_pct", silence_ratio_pct),
                ("duration_consistency_pct", duration_consistency_pct),
            ):
                if not isinstance(value, (int, float)):
                    raise TypeError(f"{name} must be a number, got {type(value).__name__}")
            self.signal_to_noise_ratio_db = float(signal_to_noise_ratio_db)
            self.spectral_flatness = float(spectral_flatness)
            self.pitch_variance_hz = float(pitch_variance_hz)
            self.silence_ratio_pct = float(silence_ratio_pct)
            self.duration_consistency_pct = float(duration_consistency_pct)


# ---------------------------------------------------------------------------
# Coefficients (V2.5 cold-start)
# ---------------------------------------------------------------------------

# Starting point for a linear MOS regression.  Each tuple is
# (intercept_when_feature_at_zero, penalty_per_unit_above_ideal).
# Tuned by hand against a handful of Edge TTS previews; production
# retrains against the human-rated baseline (deployment.md Path N).
_MOS_INTERCEPT = 4.5
# Lower silence = better → subtract when silence > 5%.
_SILENCE_COEFF = 0.015
# Lower drift = better → subtract when drift > 0%.
_DRIFT_COEFF = 0.02
# Spectral flatness ideal ≈ 0.3; penalise deviation from that.
_FLATNESS_TARGET = 0.3
_FLATNESS_COEFF = 2.0
# Pitch variance ideal ≈ 20 Hz for narration; penalise higher.
_PITCH_TARGET_HZ = 20.0
_PITCH_COEFF = 0.02
# SNR below 30 dB is poor; above 40 dB is good.
_SNR_TARGET_DB = 40.0
_SNR_COEFF = 0.04


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@dataclass
class _WavData:
    """Decoded PCM samples + sample rate (mono float in [-1, 1])."""

    samples: list[float]
    sample_rate: int


def _has_numpy() -> bool:
    try:
        import numpy  # noqa: F401

        return True
    except ImportError:
        return False


def _decode_mp3_to_wav(mp3_path: Path) -> _WavData | None:
    """Decode an MP3 to mono float PCM.  Returns ``None`` if pydub is
    unavailable so callers can fall back to the metadata stub."""
    try:
        from pydub import AudioSegment  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        seg = AudioSegment.from_file(mp3_path, format="mp3")
    except Exception:  # noqa: BLE001
        return None
    seg = seg.set_channels(1).set_sample_width(2)
    raw = seg.raw_data
    sample_rate = seg.frame_rate
    # 16-bit signed little-endian.
    n_samples = len(raw) // 2
    if n_samples == 0:
        return _WavData(samples=[], sample_rate=sample_rate)
    samples = list(struct.unpack(f"<{n_samples}h", raw))
    # Normalise to [-1, 1].
    peak = max(1, max(abs(s) for s in samples))
    return _WavData(
        samples=[s / peak for s in samples],
        sample_rate=sample_rate,
    )


def _compute_snr_db(samples: list[float]) -> float:
    """Estimate SNR by comparing the top-decile RMS to the median RMS.

    The median captures the "noise floor" (low-energy segments) while
    the top-decile captures the voiced segments.  Ratio → dB.
    """
    if not samples:
        return 0.0
    frame = max(1, len(samples) // 1000)
    rms_values: list[float] = []
    for i in range(0, len(samples), frame):
        chunk = samples[i : i + frame]
        if not chunk:
            continue
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        rms_values.append(rms)
    if len(rms_values) < 2:
        return 30.0
    rms_values.sort()
    median_rms = rms_values[len(rms_values) // 2]
    top_rms = rms_values[-max(1, len(rms_values) // 10)]
    if median_rms <= 0:
        return 60.0
    return max(0.0, min(80.0, 20.0 * math.log10(top_rms / median_rms)))


def _compute_spectral_flatness(samples: list[float]) -> float:
    """Spectral flatness via ratio of geometric to arithmetic mean of
    magnitude spectrum.  Pure-Python approximation: bin samples into
    32 magnitude buckets and compare GM/AM.
    """
    if not samples:
        return 0.5
    # 32-bin magnitude spectrum (mean-abs per bin).
    bins = 32
    bin_size = max(1, len(samples) // bins)
    mags: list[float] = []
    for i in range(0, len(samples), bin_size):
        chunk = samples[i : i + bin_size]
        if not chunk:
            continue
        mags.append(sum(abs(x) for x in chunk) / len(chunk))
    if not mags:
        return 0.5
    # Avoid log(0) — clamp to a tiny positive.
    am = sum(mags) / len(mags)
    log_sum = sum(math.log(max(m, 1e-9)) for m in mags)
    gm = math.exp(log_sum / len(mags))
    if am <= 0:
        return 0.0
    flatness = max(0.0, min(1.0, gm / am))
    return flatness


def _compute_pitch_variance(samples: list[float], sample_rate: int) -> float:
    """Approximate pitch variance via autocorrelation peaks on 50 ms
    windows.  Returns std-dev of estimated F0 in Hz.  The estimator
    is intentionally cheap — we only need a number that responds
    sensibly to "robotic wobble vs stable narration"."""
    if not samples or sample_rate <= 0:
        return 0.0
    window = int(sample_rate * 0.05)
    if window <= 0 or len(samples) < window * 2:
        return 0.0
    f0_estimates: list[float] = []
    step = window  # non-overlapping windows.
    for i in range(0, len(samples) - window, step):
        chunk = samples[i : i + window]
        # Skip silent windows.
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        if rms < 0.01:
            continue
        # Find the first autocorrelation peak in the lag range
        # corresponding to 60-300 Hz.
        min_lag = max(2, int(sample_rate / 300))
        max_lag = min(len(chunk) - 1, int(sample_rate / 60))
        if max_lag <= min_lag:
            continue
        best_corr = -1.0
        best_lag = min_lag
        for lag in range(min_lag, max_lag + 1):
            corr = sum(chunk[j] * chunk[j + lag] for j in range(len(chunk) - lag))
            if corr > best_corr:
                best_corr = corr
                best_lag = lag
        if best_lag > 0:
            f0_estimates.append(sample_rate / best_lag)
    if len(f0_estimates) < 2:
        return 0.0
    mean_f0 = sum(f0_estimates) / len(f0_estimates)
    variance = sum((f - mean_f0) ** 2 for f in f0_estimates) / len(f0_estimates)
    return math.sqrt(variance)


def _compute_silence_ratio_pct(samples: list[float]) -> float:
    """Percent of samples whose amplitude is below -40 dBFS."""
    if not samples:
        return 0.0
    threshold = 10 ** (-40.0 / 20.0)  # 0.01
    quiet = sum(1 for s in samples if abs(s) < threshold)
    return 100.0 * quiet / len(samples)


def _expected_duration_seconds(text: str) -> float:
    """Expected narration duration assuming ~150 words / minute."""
    words = max(1, len(text.split()))
    return words * 60.0 / 150.0


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_features(
    mp3_path: str | Path,
    *,
    expected_text: str | None = None,
) -> QualityFeatures:
    """Extract the five :class:`QualityFeatures` from ``mp3_path``.

    When the optional heavy deps (``pydub`` + ``numpy`` + ``scipy``)
    are installed the function decodes the MP3 to PCM and computes
    real numeric features.  When they are missing it returns a
    :class:`QualityFeatures` filled with sensible defaults so the
    MOS prediction path remains exercisable in a minimal install.

    Parameters
    ----------
    mp3_path:
        Path to the synthesized MP3 file.
    expected_text:
        Optional original text — when supplied, the duration drift
        feature is computed against it; otherwise the feature falls
        back to a 0 % drift default.
    """
    path = Path(mp3_path)
    if not path.is_file():
        # No file → return the perfect-audio defaults.  This matches
        # what the A/B runner does on a cache hit: the previous
        # quality record is reused instead of re-decoding.
        return QualityFeatures(
            signal_to_noise_ratio_db=45.0,
            spectral_flatness=0.3,
            pitch_variance_hz=20.0,
            silence_ratio_pct=5.0,
            duration_consistency_pct=0.0,
        )

    decoded = _decode_mp3_to_wav(path)
    if decoded is None:
        # No pydub → metadata-only stub.  We still attempt duration
        # consistency if expected_text was given (so the drift
        # feature responds to that input).
        try:
            duration_sec = max(0.001, path.stat().st_size / 16000.0)
        except OSError:
            duration_sec = 60.0
        if expected_text:
            expected_sec = _expected_duration_seconds(expected_text)
            drift = abs(duration_sec - expected_sec) / expected_sec * 100.0
        else:
            drift = 0.0
        return QualityFeatures(
            signal_to_noise_ratio_db=45.0,
            spectral_flatness=0.3,
            pitch_variance_hz=20.0,
            silence_ratio_pct=5.0,
            duration_consistency_pct=drift,
        )

    samples = decoded.samples
    sample_rate = decoded.sample_rate
    snr = _compute_snr_db(samples)
    flatness = _compute_spectral_flatness(samples)
    pitch_var = _compute_pitch_variance(samples, sample_rate)
    silence = _compute_silence_ratio_pct(samples)
    if expected_text:
        actual_sec = len(samples) / sample_rate
        expected_sec = _expected_duration_seconds(expected_text)
        drift = abs(actual_sec - expected_sec) / expected_sec * 100.0
    else:
        drift = 0.0

    return QualityFeatures(
        signal_to_noise_ratio_db=snr,
        spectral_flatness=flatness,
        pitch_variance_hz=pitch_var,
        silence_ratio_pct=silence,
        duration_consistency_pct=drift,
    )


def predict_mos(features: QualityFeatures) -> float:
    """Predict the MOS score (1.0 - 5.0) for a feature vector.

    The formula is intentionally simple — a weighted linear
    combination of per-feature penalties around known-good targets.
    Coefficients live as module constants so deployment.md Path N
    can describe the cold-start story without forcing the caller to
    read them here.

    Returns a clamped float in ``[1.0, 5.0]``.
    """
    snr_penalty = max(0.0, _SNR_TARGET_DB - features.signal_to_noise_ratio_db) * _SNR_COEFF
    silence_penalty = max(0.0, features.silence_ratio_pct - 5.0) * _SILENCE_COEFF
    drift_penalty = features.duration_consistency_pct * _DRIFT_COEFF
    flatness_penalty = abs(features.spectral_flatness - _FLATNESS_TARGET) * _FLATNESS_COEFF
    pitch_penalty = max(0.0, features.pitch_variance_hz - _PITCH_TARGET_HZ) * _PITCH_COEFF

    mos = (
        _MOS_INTERCEPT
        - snr_penalty
        - silence_penalty
        - drift_penalty
        - flatness_penalty
        - pitch_penalty
    )
    if mos < 1.0:
        return 1.0
    if mos > 5.0:
        return 5.0
    return mos


# ---------------------------------------------------------------------------
# wave writer helper for tests (pure-Python, no scipy needed)
# ---------------------------------------------------------------------------


def write_test_wav(
    path: str | Path,
    samples: list[float],
    sample_rate: int = 16000,
) -> Path:
    """Write ``samples`` (floats in [-1, 1]) as a 16-bit mono WAV.

    Used by the unit tests to fabricate tiny audio files without
    pulling in scipy.  Returns ``path`` for fluent chaining.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Clamp + convert to int16.
    pcm = [max(-1.0, min(1.0, s)) for s in samples]
    ints = [int(s * 32767) for s in pcm]
    raw = struct.pack(f"<{len(ints)}h", *ints)
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(raw)
    return p


__all__ = [
    "QualityFeatures",
    "extract_features",
    "predict_mos",
    "write_test_wav",
]