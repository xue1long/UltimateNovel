"""L8 Publishing — EPUB builder + Edge TTS + ElevenLabs TTS + Azure TTS (V2.4).

Public surface (re-exported so callers can write
``from publishing_epub_tts import build, synthesize``):

* :func:`publishing_epub_tts.epub.build`
* :func:`publishing_epub_tts.epub.build_metadata`
* :func:`publishing_epub_tts.tts_edge.synthesize`
* :func:`publishing_epub_tts.tts_edge.synthesize_batch`
* :func:`publishing_epub_tts.tts_edge.synthesize_azure` (V2.4)
* :func:`publishing_epub_tts.tts_azure.AzureTTSProvider` (V2.4)
* :func:`publishing_epub_tts.tts_elevenlabs.synthesize`
* :func:`publishing_epub_tts.tts_elevenlabs.list_voices`
* :func:`publishing_epub_tts.tts_elevenlabs.clone_voice` (V2.4)
* :func:`publishing_epub_tts.tts_elevenlabs.list_cloned_voices` (V2.4)
* :func:`publishing_epub_tts.tts_elevenlabs.delete_voice` (V2.4)
* :class:`publishing_epub_tts.voice_library.VoiceLibrary` (V2.4)

Heavy deps (``ebooklib``, ``edge-tts``, ``httpx``) are HARD
dependencies (W6+) — the package requires them at install time.  Each
function surfaces precise, importable ``*NotInstalledError`` /
``MissingApiKeyError`` exceptions so callers can branch without a
string-match.
"""
from __future__ import annotations

__version__ = "1.0.0"

from .epub import build
from .epub import build_metadata
from .epub import EbooklibNotInstalledError
from .tts_edge import synthesize as tts_edge_synthesize
from .tts_edge import synthesize_batch as tts_edge_synthesize_batch
from .tts_edge import synthesize_azure as tts_edge_synthesize_azure
from .tts_edge import EdgeTtsNotInstalledError, VOICE_CATALOGUE
from .tts_azure import (
    AZURE_VOICE_CATALOGUE,
    AzureMissingCredentialsError,
    AzureTtsError,
    AzureTTSProvider,
)
from .tts_elevenlabs import synthesize as tts_elevenlabs_synthesize
from .tts_elevenlabs import list_voices as tts_elevenlabs_list_voices
from .tts_elevenlabs import clone_voice as tts_elevenlabs_clone_voice
from .tts_elevenlabs import list_cloned_voices as tts_elevenlabs_list_cloned_voices
from .tts_elevenlabs import delete_voice as tts_elevenlabs_delete_voice
from .tts_elevenlabs import MissingApiKeyError
from .voice_library import (
    VoiceLibrary,
    VoiceRecord,
    register_voice as voice_library_register,
    list_voices as voice_library_list,
    delete_voice as voice_library_delete,
    get_voice as voice_library_get,
    default_voice_samples_dir,
)
# V2.5 task 2 — audio quality scoring + A/B test framework.
from .quality import (
    ABTest,
    ABTestResult,
    ABTestRunner,
    ABTestStore,
    ABResult,
    QualityFeatures,
    extract_features,
    predict_mos,
)
# V2.7 task 1 — cross-tenant A/B test marketplace.
from .quality import (
    Marketplace,
    MarketplaceListing,
    MarketplaceStore,
    PrivacyControl,
    Visibility,
)

# Convenience aliases matching the spec's naming.
build_epub = build

__all__ = [
    "__version__",
    # EPUB
    "build",
    "build_epub",
    "build_metadata",
    "EbooklibNotInstalledError",
    # Edge TTS
    "tts_edge_synthesize",
    "tts_edge_synthesize_batch",
    "tts_edge_synthesize_azure",
    "EdgeTtsNotInstalledError",
    "VOICE_CATALOGUE",
    # Azure TTS (V2.4)
    "AzureTTSProvider",
    "AzureTtsError",
    "AzureMissingCredentialsError",
    "AZURE_VOICE_CATALOGUE",
    # ElevenLabs TTS
    "tts_elevenlabs_synthesize",
    "tts_elevenlabs_list_voices",
    "tts_elevenlabs_clone_voice",
    "tts_elevenlabs_list_cloned_voices",
    "tts_elevenlabs_delete_voice",
    "MissingApiKeyError",
    # Voice library (V2.4)
    "VoiceLibrary",
    "VoiceRecord",
    "voice_library_register",
    "voice_library_list",
    "voice_library_delete",
    "voice_library_get",
    "default_voice_samples_dir",
    # Audio quality (V2.5 task 2)
    "QualityFeatures",
    "predict_mos",
    "extract_features",
    "ABTest",
    "ABTestRunner",
    "ABTestResult",
    "ABTestStore",
    "ABResult",
]