"""DOCX + Word comments backend for L6 Editor.

Produces a hand-assembled Office Open XML ``.docx`` file using only stdlib
``zipfile``. The output is a ``*.docx`` ZIP archive that starts with the
local-file header magic (``PK\x03\\x04``) and contains the minimum set of
parts Word requires to open the document:

    [Content_Types].xml
    _rels/.rels
    word/_rels/document.xml.rels
    word/document.xml
    word/comments.xml          (only if comments are provided)
    word/styles.xml            (minimal — keeps Word from warning)

Why stdlib only?
    Per ADR-0003 §5.2 (R-Phase3-W10-A), pulling in ``python-docx`` + ``lxml``
    would add runtime deps that haven't been ratified by the parent's
    dependency policy. The OOXML subset needed here (paragraphs + comments +
    minimal styles) fits in ~5 templates; staying stdlib keeps the package
    license-clean and round-trip testable without LibreOffice.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

__all__ = ["render", "Chapter", "Comment"]


# --------------------------------------------------------------------------- #
# Input dataclasses
# --------------------------------------------------------------------------- #


@dataclass
class Comment:
    """A marginal comment anchored on a substring of the body."""

    author: str
    text: str
    anchor: str = ""  # If empty, comment is unanchored but still emitted.


@dataclass
class Chapter:
    chapter_id: str
    body: str
    title: Optional[str] = None
    frontmatter: Dict[str, Any] = field(default_factory=dict)
    comments: List[Comment] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# XML helpers
# --------------------------------------------------------------------------- #

_XML_ESCAPE = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"}

_W_NS = (
    "xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\""
)


def _xml_escape(s: str) -> str:
    return "".join(_XML_ESCAPE.get(c, c) for c in s)


def _xml_preserve_space() -> str:
    return ' xml:space="preserve"'


# --------------------------------------------------------------------------- #
# Markdown → DOCX body conversion
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
_BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
_ORDERED_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_FENCE_RE = re.compile(r"^```(.*)$")
_HR_RE = re.compile(r"^[-*_]{3,}\s*$")


def _strip_frontmatter(body: str) -> tuple[Dict[str, Any], str]:
    if not body.startswith("---\n"):
        return {}, body
    lines = body.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, body
    fm: Dict[str, Any] = {}
    body_lines: List[str] = []
    in_fm = True
    for line in lines[1:]:
        if in_fm and line.strip() == "---":
            in_fm = False
            continue
        if in_fm:
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip()
        else:
            body_lines.append(line)
    return fm, "\n".join(body_lines)


def _runs_from_line(text: str) -> str:
    """Convert a single line of inline markdown to <w:r> runs (escaped)."""

    # Split on backticks first, then apply em/strong on text segments.
    tokens: List[tuple[str, str]] = []
    i = 0
    while i < len(text):
        if text[i] == "`":
            j = text.find("`", i + 1)
            if j == -1:
                tokens.append(("t", text[i:]))
                break
            tokens.append(("c", text[i + 1 : j]))
            i = j + 1
        else:
            nxt = text.find("`", i)
            if nxt == -1:
                tokens.append(("t", text[i:]))
                break
            tokens.append(("t", text[i:nxt]))
            i = nxt

    out: List[str] = []
    for kind, seg in tokens:
        if kind == "c":
            if seg:
                out.append(
                    f"<w:r><w:rPr><w:rFonts w:ascii=\"Consolas\" w:hAnsi=\"Consolas\"/></w:rPr>"
                    f"<w:t{_xml_preserve_space()}>{_xml_escape(seg)}</w:t></w:r>"
                )
            continue

        seg_left = seg
        cursor = 0
        n = len(seg_left)
        while cursor < n:
            best: Optional[tuple[int, int, str, str]] = None
            for pat, mark, wrap_open, wrap_close in [
                (re.compile(r"\*\*(.+?)\*\*"), "strong", "<w:b/>", "</w:rPr>"),
                (re.compile(r"__(.+?)__"), "strong", "<w:b/>", "</w:rPr>"),
                (re.compile(r"\*(.+?)\*"), "em", "<w:i/>", "</w:rPr>"),
                (re.compile(r"_(.+?)_"), "em", "<w:i/>", "</w:rPr>"),
            ]:
                m = pat.search(seg_left, cursor)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), m.end(), m.group(1), wrap_open)
            if best is None:
                rest = seg_left[cursor:]
                if rest:
                    out.append(f"<w:r><w:t{_xml_preserve_space()}>{_xml_escape(rest)}</w:t></w:r>")
                break
            s, e, inner, mark_open = best
            if s > cursor:
                plain = seg_left[cursor:s]
                if plain:
                    out.append(f"<w:r><w:t{_xml_preserve_space()}>{_xml_escape(plain)}</w:t></w:r>")
            out.append(
                f"<w:r><w:rPr>{mark_open}<w:t{_xml_preserve_space()}>{_xml_escape(inner)}</w:t></w:rPr></w:r>"
            )
            cursor = e
    return "".join(out) if out else f"<w:r><w:t{_xml_preserve_space()}></w:t></w:r>"


def _paragraph_run(text: str) -> str:
    return f"<w:p><w:r><w:t{_xml_preserve_space()}>{_xml_escape(text)}</w:t></w:r></w:p>"


def _paragraph_rich(runs_xml: str) -> str:
    return f"<w:p>{runs_xml}</w:p>"


def _heading(level: int, text: str) -> str:
    style = {1: "Heading1", 2: "Heading2", 3: "Heading3"}[level]
    return (
        f"<w:p><w:pPr><w:pStyle w:val=\"{style}\"/></w:pPr>"
        f"<w:r><w:t{_xml_preserve_space()}>{_xml_escape(text)}</w:t></w:r></w:p>"
    )


def _bullet_item(text: str) -> str:
    return (
        "<w:p><w:pPr><w:pStyle w:val=\"ListBullet\"/></w:pPr>"
        + _runs_from_line(text)
        + "</w:p>"
    )


def _ordered_item(text: str) -> str:
    return (
        "<w:p><w:pPr><w:pStyle w:val=\"ListNumber\"/></w:pPr>"
        + _runs_from_line(text)
        + "</w:p>"
    )


def _code_block_paragraphs(language: str, code: str) -> str:
    parts = code.rstrip("\n").split("\n")
    paras: List[str] = []
    for line in parts:
        paras.append(
            "<w:p><w:pPr><w:pStyle w:val=\"CodeBlock\"/></w:pPr>"
            f"<w:r><w:rPr><w:rFonts w:ascii=\"Consolas\" w:hAnsi=\"Consolas\"/></w:rPr>"
            f"<w:t{_xml_preserve_space()}>{_xml_escape(line)}</w:t></w:r></w:p>"
        )
    return "".join(paras) if paras else _paragraph_run("")


def _md_to_body_xml(md: str) -> str:
    blocks: List[str] = []
    lines = md.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip()
        if line.strip() == "":
            i += 1
            continue

        m = _FENCE_RE.match(line)
        if m:
            language = (m.group(1) or "").strip()
            j = i + 1
            buf: List[str] = []
            closed = False
            while j < n:
                if _FENCE_RE.match(lines[j].rstrip()):
                    closed = True
                    break
                buf.append(lines[j])
                j += 1
            blocks.append(_code_block_paragraphs(language, "\n".join(buf)))
            i = j + 1 if closed else n
            continue

        if _HR_RE.match(line):
            blocks.append('<w:p><w:pPr><w:pStyle w:val="HorizontalRule"/></w:pPr></w:p>')
            i += 1
            continue

        m = _HEADING_RE.match(line)
        if m:
            blocks.append(_heading(len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        if _BULLET_RE.match(line):
            j = i
            while j < n and _BULLET_RE.match(lines[j].rstrip()):
                blocks.append(_bullet_item(_BULLET_RE.match(lines[j].rstrip()).group(1)))  # type: ignore[union-attr]
                j += 1
            i = j
            continue

        if _ORDERED_RE.match(line):
            j = i
            while j < n and _ORDERED_RE.match(lines[j].rstrip()):
                blocks.append(_ordered_item(_ORDERED_RE.match(lines[j].rstrip()).group(2)))  # type: ignore[union-attr]
                j += 1
            i = j
            continue

        # Paragraph
        j = i
        para_lines: List[str] = []
        while j < n:
            ln = lines[j].rstrip()
            if (
                ln.strip() == ""
                or _HEADING_RE.match(ln)
                or _BULLET_RE.match(ln)
                or _ORDERED_RE.match(ln)
                or _FENCE_RE.match(ln)
                or _HR_RE.match(ln)
            ):
                break
            para_lines.append(ln)
            j += 1
        if para_lines:
            joined = " ".join(p.strip() for p in para_lines)
            blocks.append(_paragraph_rich(_runs_from_line(joined)))
        i = j

    if not blocks:
        blocks.append(_paragraph_run(""))
    return "".join(blocks)


# --------------------------------------------------------------------------- #
# DOCX parts
# --------------------------------------------------------------------------- #


def _document_xml(body_xml: str, title: Optional[str]) -> str:
    head = (
        f"<w:body>"
        + (
            _paragraph_rich(_runs_from_line(title)) if title else ""
        )
    )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        f"<w:document {_W_NS}>"
        + head
        + body_xml
        + "<w:sectPr>"
        + "<w:pgSz w:w=\"12240\" w:h=\"15840\"/>"
        + "<w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\" "
        + "w:header=\"720\" w:footer=\"720\" w:gutter=\"0\"/>"
        + "</w:sectPr>"
        + "</w:body>"
        + "</w:document>"
    )


def _styles_xml() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        f"<w:styles {_W_NS}>"
        + "<w:style w:type=\"paragraph\" w:default=\"1\" w:styleId=\"Normal\">"
        + "<w:name w:val=\"Normal\"/>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"Heading1\">"
        + "<w:name w:val=\"heading 1\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:outlineLvl w:val=\"0\"/></w:pPr>"
        + "<w:rPr><w:b/><w:sz w:val=\"36\"/></w:rPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"Heading2\">"
        + "<w:name w:val=\"heading 2\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:outlineLvl w:val=\"1\"/></w:pPr>"
        + "<w:rPr><w:b/><w:sz w:val=\"30\"/></w:rPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"Heading3\">"
        + "<w:name w:val=\"heading 3\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:outlineLvl w:val=\"2\"/></w:pPr>"
        + "<w:rPr><w:b/><w:sz w:val=\"26\"/></w:rPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"ListBullet\">"
        + "<w:name w:val=\"List Bullet\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:ind w:left=\"720\"/></w:pPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"ListNumber\">"
        + "<w:name w:val=\"List Number\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:ind w:left=\"720\"/></w:pPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"CodeBlock\">"
        + "<w:name w:val=\"Code Block\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:pBdr>"
        + "<w:top w:val=\"single\" w:sz=\"4\" w:color=\"808080\"/>"
        + "<w:bottom w:val=\"single\" w:sz=\"4\" w:color=\"808080\"/>"
        + "</w:pBdr><w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"F0F0F0\"/>"
        + "</w:pPr>"
        + "</w:style>"
        + "<w:style w:type=\"paragraph\" w:styleId=\"HorizontalRule\">"
        + "<w:name w:val=\"Horizontal Rule\"/><w:basedOn w:val=\"Normal\"/>"
        + "<w:pPr><w:pBdr>"
        + "<w:bottom w:val=\"single\" w:sz=\"6\" w:color=\"000000\"/>"
        + "</w:pBdr></w:pPr></w:style>"
        + "</w:styles>"
    )


def _content_types_xml(has_comments: bool) -> str:
    overrides = [
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>',
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>',
    ]
    if has_comments:
        overrides.append(
            '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
        )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + "".join(overrides)
        + "</Types>"
    )


def _rels_root() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )


def _rels_document(has_comments: bool) -> str:
    rels = (
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    if has_comments:
        rels += (
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
        )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        + rels
        + "</Relationships>"
    )


def _comments_xml(comments: List[Comment]) -> str:
    parts: List[str] = []
    for idx, c in enumerate(comments):
        parts.append(
            f"<w:comment w:id=\"{idx}\" w:author=\"{_xml_escape(c.author)}\" "
            f"w:initials=\"{_xml_escape((c.author[:1] or 'X').upper())}\" "
            f"w:date=\"2026-07-03T00:00:00Z\">"
            f"<w:p><w:r><w:t{_xml_preserve_space()}>{_xml_escape(c.text)}</w:t></w:r></w:p>"
            f"</w:comment>"
        )
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        f"<w:comments {_W_NS}>"
        + "".join(parts)
        + "</w:comments>"
    )


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def render(chapter: Union[Chapter, Dict[str, Any]], protocol: str, output_path: Optional[str] = None) -> str:
    """Render a chapter using the DOCX protocol.

    Args:
        chapter: Either a :class:`Chapter` or a dict with the same keys.
        protocol: Must be ``"docx"``. Any other value raises ``ValueError``.
        output_path: Filesystem path to write the .docx file to.

    Returns:
        The absolute path of the written .docx file.

    Raises:
        ValueError: on unsupported protocol or empty body.
    """

    if protocol != "docx":
        raise ValueError(
            f"editor-docx only handles protocol='docx'; got {protocol!r}"
        )

    if isinstance(chapter, dict):
        chapter = Chapter(
            chapter_id=chapter["chapter_id"],
            body=chapter["body"],
            title=chapter.get("title"),
            frontmatter=chapter.get("frontmatter", {}) or {},
            comments=[
                Comment(**c) if isinstance(c, dict) else c
                for c in (chapter.get("comments") or [])
            ],
        )

    if not isinstance(chapter, Chapter):
        raise TypeError(
            f"chapter must be a Chapter or dict; got {type(chapter).__name__}"
        )
    if not chapter.body or not chapter.body.strip():
        raise ValueError("chapter.body is empty; nothing to render")

    fm, body_no_fm = _strip_frontmatter(chapter.body)
    body_xml = _md_to_body_xml(body_no_fm)
    has_comments = bool(chapter.comments)

    target = Path(output_path) if output_path else Path(f"{chapter.chapter_id}.docx")
    target.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _content_types_xml(has_comments))
        z.writestr("_rels/.rels", _rels_root())
        z.writestr("word/_rels/document.xml.rels", _rels_document(has_comments))
        z.writestr("word/document.xml", _document_xml(body_xml, chapter.title))
        z.writestr("word/styles.xml", _styles_xml())
        if has_comments:
            z.writestr("word/comments.xml", _comments_xml(chapter.comments))

    return str(target.resolve())
