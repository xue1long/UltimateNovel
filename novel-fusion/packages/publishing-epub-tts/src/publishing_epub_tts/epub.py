"""EPUB builder — ``ebooklib`` wrapper (Phase 5 S3 W6 real implementation).

W6 (current): real implementation that builds a single ``.epub`` file
from a list of chapter strings using ``ebooklib``.  Chapters are rendered
from markdown to HTML, wrapped in :class:`ebooklib.epub.EpubHtml` items,
and stitched into a spine + TOC.

W1 frame is preserved as a thin compat layer (lazy import + clear error)
so the package still imports cleanly on a workstation that doesn't have
``ebooklib`` / ``lxml`` installed yet.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any


class EbooklibNotInstalledError(RuntimeError):
    """Raised when ``ebooklib`` (and its ``lxml`` transitive dep) is missing.

    Subclass of :class:`RuntimeError` so callers can branch on
    ``isinstance(e, RuntimeError)`` while still being able to catch the
    specific class for an install-hint message.
    """

    def __init__(self, exc: BaseException | None = None) -> None:
        msg = (
            "ebooklib is not installed. Install the optional 'epub' extra: "
            'pip install "novel-fusion-publishing-epub-tts[epub]"'
        )
        if exc is not None:
            msg = f"{msg} (original ImportError: {exc})"
        super().__init__(msg)


# ---------------------------------------------------------------------------
# Public API (W6)
# ---------------------------------------------------------------------------


def _slugify_chapter_title(title: str, index: int) -> str:
    """Turn a chapter title into a filesystem-safe slug.

    Empty / non-string titles fall back to ``"chapter-NN"``.
    """
    if not isinstance(title, str) or not title.strip():
        return f"chapter-{index:02d}"
    # Replace whitespace with hyphens, strip non-alnum (keep CJK + ascii).
    slug = re.sub(r"\s+", "-", title.strip())
    slug = re.sub(r"(?u)[^-\w一-鿿]", "", slug)
    slug = slug.strip("-") or f"chapter-{index:02d}"
    return slug[:64]


def _detect_language(chapters: list[str]) -> str:
    """Pick a reasonable default language for the EPUB metadata.

    Strategy: if any chapter contains CJK characters, default to zh-CN;
    otherwise en-US.  The W1 spec said "zh-CN or detect from chapters"
    — we ship the simple heuristic.
    """
    cjk_re = re.compile(r"[一-鿿]")
    sample = " ".join(chapters[:5]) if chapters else ""
    if cjk_re.search(sample):
        return "zh-CN"
    return "en-US"


def build_metadata(
    chapters: list[str],
    title: str,
    author: str,
) -> dict[str, Any]:
    """Return a JSON-serialisable metadata dict for ``build()``.

    Mirrors what will be written into ``<metadata>`` of the generated
    ``.epub`` — used by the W7 MCP ``export_epub`` tool for the
    ``build_metadata`` sidecar and for the auditor's pre-render lint.
    """
    return {
        "title": title,
        "author": author,
        "language": _detect_language(chapters),
        "chapter_count": len(chapters),
        "chapter_hashes": [
            hashlib.sha256((c or "").encode("utf-8")).hexdigest()[:16]
            for c in chapters
        ],
        "slug_prefixes": [
            _slugify_chapter_title(f"Chapter {i + 1}", i)
            for i in range(len(chapters))
        ],
    }


def build(
    chapters: list[str],
    title: str,
    author: str,
    output: Path,
) -> Path:
    """Build a single EPUB file from a list of markdown chapter strings.

    Parameters
    ----------
    chapters:
        Chapter bodies in book order.  Each entry is rendered from
        markdown to HTML via the :mod:`markdown` package; the
        first ``#`` / ``##`` heading (if present) becomes the chapter
        title in the TOC.
    title / author:
        Embedded into ``<metadata>`` (DC.title / DC.creator) and the
        spine's title page.
    output:
        Destination ``.epub`` path.  Parent directories are created
        automatically.

    Returns
    -------
    :class:`pathlib.Path`
        The same ``output`` path, for fluent chaining.

    Raises
    ------
    ValueError
        When ``chapters`` is empty or ``title``/``author`` is missing.
    EbooklibNotInstalledError
        When ``ebooklib`` (or its ``lxml`` dep) is not importable.
    """
    # -------------------------------------------------------------------------
    # Pre-conditions
    # -------------------------------------------------------------------------
    if not chapters:
        raise ValueError("build() requires at least one chapter")
    if not title or not title.strip():
        raise ValueError("build() requires a non-empty title")
    if not author or not author.strip():
        raise ValueError("build() requires a non-empty author")

    # -------------------------------------------------------------------------
    # Lazy import of heavy deps
    # -------------------------------------------------------------------------
    try:
        import ebooklib  # noqa: F401  presence check
        from ebooklib import epub as _epub
    except ImportError as exc:  # pragma: no cover - exercised in tests
        raise EbooklibNotInstalledError(exc) from exc

    try:
        import markdown as _md
    except ImportError as exc:  # pragma: no cover - exercised in tests
        raise RuntimeError(
            "markdown is not installed — required by epub.build(). "
            'pip install "novel-fusion-markdown>=3.5"'
        ) from exc

    # -------------------------------------------------------------------------
    # Build the book
    # -------------------------------------------------------------------------
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    book = _epub.EpubBook()
    book.set_identifier(
        hashlib.sha256(f"{title}|{author}|{len(chapters)}".encode("utf-8")).hexdigest()
    )
    book.set_title(title)
    book.set_language(_detect_language(chapters))
    book.add_author(author)

    # -------------------------------------------------------------------------
    # Chapter items
    # -------------------------------------------------------------------------
    chapter_items: list[Any] = []
    md_renderer = _md.Markdown(extensions=["extra", "sane_lists"])

    for i, body in enumerate(chapters):
        # Re-render the markdown per chapter so the renderer state is
        # fresh (markdown.Markdown is not re-entrant).
        md_renderer.reset()
        html_body = md_renderer.convert(body or "")

        # Try to lift the first H1 / H2 as the chapter title.
        chapter_title = f"Chapter {i + 1}"
        m = re.search(r"^\s*<(h1|h2)[^>]*>(.*?)</\1>", html_body, re.MULTILINE | re.DOTALL)
        if m:
            chapter_title = re.sub(r"<[^>]+>", "", m.group(2)).strip() or chapter_title

        slug = _slugify_chapter_title(chapter_title, i)
        file_name = f"{slug}.xhtml"

        item = _epub.EpubHtml(
            title=chapter_title,
            file_name=file_name,
            lang=book.language,
        )
        item.content = (
            f'<?xml version="1.0" encoding="utf-8"?>\n'
            f'<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml">\n'
            f'<head><title>{chapter_title}</title></head>\n'
            f"<body><h1>{chapter_title}</h1>\n{html_body}\n</body></html>"
        ).encode("utf-8")
        chapter_items.append(item)

        book.add_item(item)
        book.toc.append(_epub.Link(file_name, chapter_title, file_name))

    # -------------------------------------------------------------------------
    # Spine + nav
    # -------------------------------------------------------------------------
    book.add_item(_epub.EpubNcx())
    book.add_item(_epub.EpubNav())
    book.spine = ["nav", *chapter_items]

    # -------------------------------------------------------------------------
    # Write
    # -------------------------------------------------------------------------
    # V1.9 / ADR-0026 — wrap the write in a histogram + counter pair so
    # the Grafana "Publishing Pipeline P95 Duration" + "Publishing
    # Pipeline Failure Rate" panels have data.  Recording lives in a
    # finally block so failures (ebooklib crash, write_epub error) are
    # still surfaced with success="false".
    write_t0 = time.monotonic()
    success = False
    try:
        _epub.write_epub(str(output), book, {})
        success = True
    finally:
        try:
            from web_monolith.observability import (
                record_publishing_duration,
                record_publishing_event,
            )
            record_publishing_duration(
                kind="epub", package="publishing-epub-tts",
                seconds=max(0.0, time.monotonic() - write_t0),
            )
            record_publishing_event(
                kind="epub", package="publishing-epub-tts",
                success=success,
            )
        except Exception:  # noqa: BLE001
            pass

    # V1.8 / ADR-0024 §6 — emit ``epub-built`` so the editorial dashboard
    # shows the EPUB completion.  Lazy import + broad except so a missing
    # web_monolith never breaks the EPUB build.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "epub-built",
            project_id="*",
            chapter_id="*",
            payload={
                "chapter_count": len(chapters),
                "output_path": str(output),
                "title": title,
                "author": author,
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return output


__all__ = [
    "build",
    "build_metadata",
    "EbooklibNotInstalledError",
    "_slugify_chapter_title",
    "_detect_language",
]
