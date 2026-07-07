"""L8 chapter export dispatcher — unify EPUB / TXT / Markdown output (Task 2.1).

This module sits on top of the existing ``publishing_epub_tts.epub.build``
and re-uses its battle-tested EPUB pipeline.  It adds:

* :class:`ExportRequest` — pure-Python dataclass that captures the
  shape of an "export these chapters in this format" request, so the
  web monolith route can hand off to a function-typed API instead of
  growing yet another HTTP-handler-shaped protocol.
* :func:`export_epub` — thin wrapper around :func:`epub.build` that
  reads chapter metadata from the supplied chapter dicts and writes
  to an in-memory :class:`io.BytesIO` (so the caller can serve the
  bytes directly without touching disk).
* :func:`export_txt` — concatenate chapter bodies with a ``# Title``
  heading and ``\\n\\n`` separators so the resulting plain text is
  readable in any reader.
* :func:`export_markdown` — concatenate chapter bodies as-is (the
  chapters are already markdown); we still insert a ``# Title``
  prefix when a chapter has one so downstream renderers can build a
  TOC.
* :func:`unified_export` — single entry point used by the
  ``/projects/{pid}/export`` FastAPI route.  Picks the right
  exporter based on ``request.format`` and returns the final bytes
  + media type + filename.

The format string is intentionally free-form here (``Literal`` is
enforced at the HTTP boundary by ``web_monolith.schemas``).  Unknown
formats raise :class:`UnsupportedExportFormatError` so the route
layer can translate that to a clean 400.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Mapping

from .epub import EbooklibNotInstalledError, build as _build_epub

ExportFormat = Literal["epub", "txt", "md"]

# -- MIME types the web monolith will surface in the Content-Type header --
MEDIA_TYPES: dict[str, str] = {
    "epub": "application/epub+zip",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}

# -- File extensions used when crafting the Content-Disposition filename --
EXTENSIONS: dict[str, str] = {
    "epub": ".epub",
    "txt": ".txt",
    "md": ".md",
}


class UnsupportedExportFormatError(ValueError):
    """Raised when :func:`unified_export` gets an unknown format string."""

    def __init__(self, fmt: str) -> None:
        super().__init__(
            f"不支持的导出格式 '{fmt}' — 必须是 epub / txt / md 之一"
        )
        self.fmt = fmt


@dataclass(frozen=True)
class ExportRequest:
    """A single export request, decoupled from the HTTP layer.

    Attributes
    ----------
    format:
        Output format.  ``epub`` / ``txt`` / ``md``.
    chapters:
        Ordered list of chapter dicts.  Each dict must carry at least
        ``chapter_id`` / ``title`` / ``body_md``; other keys are
        ignored.  Order matters — chapters are exported in the order
        given.
    title:
        Book title.  Falls back to the first chapter's title when
        empty.
    author:
        Book author.  Falls back to ``"Unknown"`` when empty (EPUB
        metadata requires a non-empty author).
    project_id:
        Optional project id, used to make the export filename
        deterministic.  Defaults to ``"export"``.
    """

    format: str
    chapters: list[dict[str, Any]] = field(default_factory=list)
    title: str = ""
    author: str = ""
    project_id: str = "export"

    def normalized(self) -> "ExportRequest":
        """Return a copy with format lower-cased and missing fields filled.

        Used by :func:`unified_export` to give downstream functions the
        contract they expect without each function having to redo the
        same normalisation.
        """
        fmt = (self.format or "").strip().lower()
        title = (self.title or "").strip()
        if not title and self.chapters:
            title = str(self.chapters[0].get("title") or "Untitled").strip()
        author = (self.author or "").strip() or "Unknown"
        return ExportRequest(
            format=fmt,
            chapters=list(self.chapters),
            title=title or "Untitled",
            author=author,
            project_id=self.project_id or "export",
        )


def _chapter_body(chapter: Mapping[str, Any]) -> str:
    """Return the chapter body text (or ``""`` when missing)."""
    body = chapter.get("body_md")
    return body if isinstance(body, str) else ""


def _chapter_title(chapter: Mapping[str, Any]) -> str:
    """Return the chapter title (or ``chapter_id`` / ``"Untitled"``)."""
    title = chapter.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    cid = chapter.get("chapter_id")
    if isinstance(cid, str) and cid.strip():
        return cid.strip()
    return "Untitled"


# ---------------------------------------------------------------------------
# EPUB
# ---------------------------------------------------------------------------


def export_epub(request: ExportRequest) -> bytes:
    """Build an EPUB in memory and return the raw bytes.

    Re-uses :func:`publishing_epub_tts.epub.build` so we keep one
    authoritative EPUB pipeline (metadata, TOC, spine, nav).
    """
    req = request.normalized()
    if not req.chapters:
        raise ValueError("export_epub requires at least one chapter")
    chapter_bodies = [_chapter_body(c) for c in req.chapters]
    out = io.BytesIO()
    # ``build`` writes via ``Path`` + ``write_epub`` which can take any
    # path-like object.  We use a real Path on a NamedTemporaryFile
    # because ebooklib's writer expects an OS-level file.
    import tempfile

    tmp_path: Path
    with tempfile.NamedTemporaryFile(
        prefix="export-", suffix=".epub", delete=False
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        _build_epub(
            chapters=chapter_bodies,
            title=req.title,
            author=req.author,
            output=tmp_path,
        )
        out.write(tmp_path.read_bytes())
    finally:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
    return out.getvalue()


# ---------------------------------------------------------------------------
# TXT
# ---------------------------------------------------------------------------


def export_txt(request: ExportRequest) -> bytes:
    """Build a UTF-8 plain-text export.

    Each chapter is prefixed with ``# {title}`` so the output is
    readable in any text viewer, and separated by a blank line.  The
    title and author metadata is repeated as a short header at the
    top of the file.
    """
    req = request.normalized()
    if not req.chapters:
        raise ValueError("export_txt requires at least one chapter")
    parts: list[str] = []
    parts.append(f"# {req.title}")
    parts.append(f"作者：{req.author}")
    parts.append("")
    for chapter in req.chapters:
        title = _chapter_title(chapter)
        body = _chapter_body(chapter).strip()
        parts.append(f"# {title}")
        parts.append("")
        if body:
            parts.append(body)
        parts.append("")
    text = "\n".join(parts).rstrip() + "\n"
    return text.encode("utf-8")


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------


def export_markdown(request: ExportRequest) -> bytes:
    """Build a UTF-8 markdown export.

    Chapters are concatenated as-is (they are already markdown), but
    each chapter is preceded by a ``# {title}`` heading when the
    chapter body does not already start with one — this keeps the
    resulting document parseable by any markdown renderer without
    duplicate headings.  A short front-matter block (``---`` /
    title / author / project_id) is prepended.
    """
    req = request.normalized()
    if not req.chapters:
        raise ValueError("export_markdown requires at least one chapter")
    parts: list[str] = []
    parts.append("---")
    parts.append(f"title: {req.title}")
    parts.append(f"author: {req.author}")
    if req.project_id and req.project_id != "export":
        parts.append(f"project_id: {req.project_id}")
    parts.append("---")
    parts.append("")
    parts.append(f"# {req.title}")
    parts.append("")
    for chapter in req.chapters:
        title = _chapter_title(chapter)
        body = _chapter_body(chapter)
        # Avoid duplicate H1 if the chapter body already starts with one.
        first_line = body.lstrip().split("\n", 1)[0] if body else ""
        if not first_line.startswith("# "):
            parts.append(f"# {title}")
            parts.append("")
        if body:
            parts.append(body.rstrip())
        parts.append("")
    md = "\n".join(parts).rstrip() + "\n"
    return md.encode("utf-8")


# ---------------------------------------------------------------------------
# Unified dispatcher
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExportResult:
    """The final bytes + headers needed by the web monolith route.

    Attributes
    ----------
    body:
        Raw file bytes ready to ship as the HTTP response body.
    media_type:
        ``Content-Type`` header value (already includes charset for
        text formats).
    filename:
        ``Content-Disposition: attachment; filename=...`` value.
    format:
        Echo of the requested format (lower-cased).
    """

    body: bytes
    media_type: str
    filename: str
    format: str


def _safe_filename_segment(s: str) -> str:
    """Trim / sanitise an arbitrary string for use in a download filename.

    Strips path separators and control chars; collapses whitespace to
    single hyphens so the resulting filename is safe across Windows /
    macOS / Linux.
    """
    import re

    cleaned = re.sub(r"\s+", "-", s.strip())
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "", cleaned)
    return cleaned or "export"


def unified_export(request: ExportRequest) -> ExportResult:
    """Dispatch a single :class:`ExportRequest` to the right exporter.

    Raises
    ------
    UnsupportedExportFormatError
        When ``request.format`` is not one of ``epub`` / ``txt`` / ``md``.
    EbooklibNotInstalledError
        Propagated from :func:`epub.build` when ``ebooklib`` / ``lxml``
        are missing — the route layer catches this and returns 501.
    ValueError
        When the chapter list is empty (raised by the per-format
        exporters; the route translates to 400).
    """
    req = request.normalized()
    fmt = req.format
    if fmt not in MEDIA_TYPES:
        raise UnsupportedExportFormatError(fmt)

    if fmt == "epub":
        body = export_epub(req)
    elif fmt == "txt":
        body = export_txt(req)
    elif fmt == "md":
        body = export_markdown(req)
    else:  # pragma: no cover — guarded by the MEDIA_TYPES check above.
        raise UnsupportedExportFormatError(fmt)

    ext = EXTENSIONS[fmt]
    base = _safe_filename_segment(req.title or req.project_id)
    filename = f"{base}{ext}"
    return ExportResult(
        body=body,
        media_type=MEDIA_TYPES[fmt],
        filename=filename,
        format=fmt,
    )


__all__ = [
    "ExportFormat",
    "ExportRequest",
    "ExportResult",
    "MEDIA_TYPES",
    "EXTENSIONS",
    "UnsupportedExportFormatError",
    "export_epub",
    "export_txt",
    "export_markdown",
    "unified_export",
    # Re-export so callers can ``from publishing_epub_tts.export import
    # EbooklibNotInstalledError`` without reaching into ``.epub``.
    "EbooklibNotInstalledError",
]