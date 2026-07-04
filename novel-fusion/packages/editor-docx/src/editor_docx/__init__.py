"""L6 Editor DOCX backend (Phase 3 W10).

Exposes :func:`render` implementing the unified ``editor.render(chapter,
protocol) -> output_path`` contract. Protocol chosen by
``fusion-manifest.public_api.protocol == "docx"``.

Uses stdlib :mod:`zipfile` only; no python-docx, no lxml.
"""

from .backend import render, Chapter, Comment

__all__ = ["render", "Chapter", "Comment"]
__version__ = "1.0.0"
