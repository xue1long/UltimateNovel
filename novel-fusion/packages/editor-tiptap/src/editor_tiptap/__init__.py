"""L6 Editor Tiptap backend (Phase 3 W10).

Exposes :func:`render` implementing the unified ``editor.render(chapter,
protocol) -> output_path`` contract. Protocol chosen by
``fusion-manifest.public_api.protocol == "tiptap"``.
"""

from .backend import render, Chapter, TiptapDoc

__all__ = ["render", "Chapter", "TiptapDoc"]
__version__ = "1.0.0"
