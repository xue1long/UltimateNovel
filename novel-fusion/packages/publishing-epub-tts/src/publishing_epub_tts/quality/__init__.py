"""Audio quality scoring + A/B test framework (V2.5 task 2 — MOS + ab_test).

Public surface
--------------

MOS prediction
~~~~~~~~~~~~~~

* :class:`publishing_epub_tts.quality.mos_model.QualityFeatures`
  — typed pydantic model with the 5 quality features extracted from
  synthesized MP3 files.
* :func:`publishing_epub_tts.quality.mos_model.predict_mos`
  — weighted linear regression mapping features to a 1.0-5.0 MOS score.
* :func:`publishing_epub_tts.quality.mos_model.extract_features`
  — feature extraction from an MP3 path (uses ``pydub`` +
  ``scipy.io.wavfile`` + ``numpy`` when available; falls back to a
  pure-Python stub when those heavy deps are missing).

A/B test framework
~~~~~~~~~~~~~~~~~~

* :class:`publishing_epub_tts.quality.ab_test.ABTest`
* :class:`publishing_epub_tts.quality.ab_test.ABTestRunner`
* :class:`publishing_epub_tts.quality.ab_test.ABTestResult`
* :class:`publishing_epub_tts.quality.storage.ABTestStore`

A/B test marketplace (V2.7 task 1)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* :class:`publishing_epub_tts.quality.marketplace.Marketplace`
* :class:`publishing_epub_tts.quality.marketplace.MarketplaceListing`
* :class:`publishing_epub_tts.quality.privacy.PrivacyControl`

Notes
-----
* MOS predictions are ADVISORY only — they never block a chapter
  commit (V1.7 #19 contract preserved).
* ``numpy`` / ``scipy`` / ``pydub`` are optional; the implementation
  degrades to a pure-Python stub so the package still imports on a
  minimal install.
"""
from __future__ import annotations

from .ab_test import ABTest, ABTestResult, ABTestRunner
from .marketplace import (
    Marketplace,
    MarketplaceListing,
    MarketplaceStore,
    Visibility,
)
from .mos_model import QualityFeatures, extract_features, predict_mos
from .privacy import PrivacyControl
from .storage import ABResult, ABTestStore

__all__ = [
    "QualityFeatures",
    "predict_mos",
    "extract_features",
    "ABTest",
    "ABTestRunner",
    "ABTestResult",
    "ABTestStore",
    "ABResult",
    "Marketplace",
    "MarketplaceListing",
    "MarketplaceStore",
    "Visibility",
    "PrivacyControl",
]
