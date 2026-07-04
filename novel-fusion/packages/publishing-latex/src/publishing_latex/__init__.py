"""L8 publishing-latex package — Pandoc + xelatex PDF/TeX pipeline (Phase 5 W3-W5)."""
from __future__ import annotations

from . import pandoc
from . import pipeline
from . import multi_volume
from . import bib
from . import index
from .pipeline import publish
from .pandoc import compile, is_available, PandocNotInstalledError, PandocCompileError
from .multi_volume import multi_volume_publish, VolumeSpec, VolumeSpecError
from .bib import resolve_bibliography, BibParseError
from .index import build_index

__version__ = "1.0.0"
__all__ = [
    "pandoc",
    "pipeline",
    "multi_volume",
    "bib",
    "index",
    "publish",
    "compile",
    "is_available",
    "multi_volume_publish",
    "VolumeSpec",
    "VolumeSpecError",
    "resolve_bibliography",
    "BibParseError",
    "build_index",
    "PandocNotInstalledError",
    "PandocCompileError",
    "__version__",
]