"""Tiptap rich-text backend for L6 Editor.

Translates a Markdown chapter (with optional YAML frontmatter) into a
Tiptap-compatible JSON document of shape::

    {"type": "doc", "content": [<block>, ...]}

Block kinds produced:
  - heading  (attrs.level 1-3; #/##/###)
  - paragraph
  - bullet_list / list_item / paragraph (for lines starting with "- ")
  - ordered_list / list_item / paragraph (for lines starting with "N. ")
  - code_block (fenced ``` ... ```)
  - horizontal_rule (lines containing only "---")
  - paragraph (default fallback)

Inline marks:
  - em ( *...* / _..._ )
  - strong ( **...** / __...__ )
  - code ( `...` )
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

__all__ = ["render", "Chapter", "TiptapDoc"]


# --------------------------------------------------------------------------- #
# Input / Output dataclasses
# --------------------------------------------------------------------------- #


@dataclass
class Chapter:
    """Minimal chapter payload accepted by :func:`render`."""

    chapter_id: str
    body: str
    title: Optional[str] = None
    frontmatter: Dict[str, Any] = field(default_factory=dict)


# Convenience alias; the actual JSON document is a nested dict.
TiptapDoc = Dict[str, Any]


# --------------------------------------------------------------------------- #
# Markdown → Tiptap converters
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
_BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
_ORDERED_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_FENCE_RE = re.compile(r"^```(.*)$")
_HR_RE = re.compile(r"^[-*_]{3,}\s*$")

_FENCE_OPEN = "```"
_FENCE_CLOSE = "```"


_INLINE_PATTERNS = [
    # order matters: strong before em, code last so it captures raw backticks
    (re.compile(r"\*\*(.+?)\*\*"), "strong"),
    (re.compile(r"__(.+?)__"), "strong"),
    (re.compile(r"\*(.+?)\*"), "em"),
    (re.compile(r"_(.+?)_"), "em"),
    (re.compile(r"`([^`]+)`"), "code"),
]


def _parse_inline(text: str) -> List[Dict[str, Any]]:
    """Parse inline markdown into a list of Tiptap text nodes."""

    if text == "":
        return []

    # 1) Extract code spans first by tokenising on backticks.
    tokens: List[tuple[str, str]] = []  # (kind, content); kind in {"text","code"}
    i = 0
    while i < len(text):
        if text[i] == "`":
            j = text.find("`", i + 1)
            if j == -1:
                tokens.append(("text", text[i:]))
                break
            tokens.append(("code", text[i + 1 : j]))
            i = j + 1
        else:
            nxt = text.find("`", i)
            if nxt == -1:
                tokens.append(("text", text[i:]))
                break
            tokens.append(("text", text[i:nxt]))
            i = nxt

    # 2) For each text segment, apply em/strong regexes and split further.
    out: List[Dict[str, Any]] = []
    for kind, seg in tokens:
        if kind == "code":
            if seg:
                out.append({"type": "text", "text": seg, "marks": [{"type": "code"}]})
            continue
        # text segment: split on strong/em
        cursor = 0
        n = len(seg)
        while cursor < n:
            # find earliest match among strong/em
            best: Optional[tuple[int, int, str, str]] = None
            for pat, mark in [
                (re.compile(r"\*\*(.+?)\*\*"), "strong"),
                (re.compile(r"__(.+?)__"), "strong"),
                (re.compile(r"\*(.+?)\*"), "em"),
                (re.compile(r"_(.+?)_"), "em"),
            ]:
                m = pat.search(seg, cursor)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), m.end(), m.group(1), mark)
            if best is None:
                rest = seg[cursor:]
                if rest:
                    out.append({"type": "text", "text": rest})
                break
            s, e, inner, mark = best
            if s > cursor:
                out.append({"type": "text", "text": seg[cursor:s]})
            out.append({"type": "text", "text": inner, "marks": [{"type": mark}]})
            cursor = e
    # merge adjacent text nodes with identical mark sets
    merged: List[Dict[str, Any]] = []
    for node in out:
        if (
            merged
            and merged[-1]["type"] == "text"
            and node["type"] == "text"
            and merged[-1].get("marks") == node.get("marks")
        ):
            merged[-1]["text"] += node["text"]
        else:
            merged.append(dict(node))
    return merged


def _paragraph(text: str) -> Dict[str, Any]:
    """Build a paragraph node from a line of text."""

    content = _parse_inline(text)
    if not content:
        content = [{"type": "text", "text": ""}]
    return {"type": "paragraph", "content": content}


def _heading(level: int, text: str) -> Dict[str, Any]:
    content = _parse_inline(text) or [{"type": "text", "text": text}]
    return {
        "type": "heading",
        "attrs": {"level": level},
        "content": content,
    }


def _code_block(language: str, code: str) -> Dict[str, Any]:
    attrs: Dict[str, Any] = {}
    if language:
        attrs["language"] = language
    return {
        "type": "codeBlock",
        "attrs": attrs,
        "content": [{"type": "text", "text": code.rstrip("\n")}],
    }


def _hr() -> Dict[str, Any]:
    return {"type": "horizontalRule"}


def _bullet_list(items: List[str]) -> Dict[str, Any]:
    return {
        "type": "bulletList",
        "content": [
            {"type": "listItem", "content": [_paragraph(item)]}
            for item in items
        ],
    }


def _ordered_list(items: List[str]) -> Dict[str, Any]:
    return {
        "type": "orderedList",
        "content": [
            {"type": "listItem", "content": [_paragraph(item)]}
            for item in items
        ],
    }


# --------------------------------------------------------------------------- #
# Block-level parser
# --------------------------------------------------------------------------- #


def _strip_frontmatter(body: str) -> tuple[Dict[str, Any], str]:
    """Pull YAML-ish frontmatter (``--- key: val ---``) out of the body."""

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


def _markdown_to_blocks(md: str) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    lines = md.splitlines()

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.rstrip()

        # Blank line
        if stripped.strip() == "":
            i += 1
            continue

        # Fenced code block
        m = _FENCE_RE.match(stripped)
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
            blocks.append(_code_block(language, "\n".join(buf)))
            i = j + 1 if closed else n
            continue

        # Horizontal rule
        if _HR_RE.match(stripped):
            blocks.append(_hr())
            i += 1
            continue

        # Heading
        m = _HEADING_RE.match(stripped)
        if m:
            blocks.append(_heading(len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        # Bullet list (consecutive)
        if _BULLET_RE.match(stripped):
            j = i
            items: List[str] = []
            while j < n and _BULLET_RE.match(lines[j].rstrip()):
                items.append(_BULLET_RE.match(lines[j].rstrip()).group(1))  # type: ignore[union-attr]
                j += 1
            blocks.append(_bullet_list(items))
            i = j
            continue

        # Ordered list (consecutive)
        if _ORDERED_RE.match(stripped):
            j = i
            items = []
            while j < n and _ORDERED_RE.match(lines[j].rstrip()):
                items.append(_ORDERED_RE.match(lines[j].rstrip()).group(2))  # type: ignore[union-attr]
                j += 1
            blocks.append(_ordered_list(items))
            i = j
            continue

        # Paragraph: greedy until blank line / structural line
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
            blocks.append(_paragraph(" ".join(line.strip() for line in para_lines)))
        i = j

    return blocks


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def render(chapter: Union[Chapter, Dict[str, Any]], protocol: str, output_path: Optional[str] = None) -> str:
    """Render a chapter using the Tiptap protocol.

    Args:
        chapter: Either a :class:`Chapter` instance or a dict with the same keys.
        protocol: Must be ``"tiptap"``. Any other value raises ``ValueError``.
        output_path: Filesystem path to write the JSON document to. If
            omitted, a sibling path is derived from ``chapter.chapter_id``.

    Returns:
        The absolute path of the written JSON file.

    Raises:
        ValueError: on unsupported protocol or empty body.
    """

    if protocol != "tiptap":
        raise ValueError(
            f"editor-tiptap only handles protocol='tiptap'; got {protocol!r}"
        )

    if isinstance(chapter, dict):
        chapter = Chapter(
            chapter_id=chapter["chapter_id"],
            body=chapter["body"],
            title=chapter.get("title"),
            frontmatter=chapter.get("frontmatter", {}) or {},
        )

    if not isinstance(chapter, Chapter):
        raise TypeError(
            f"chapter must be a Chapter or dict; got {type(chapter).__name__}"
        )
    if not chapter.body or not chapter.body.strip():
        raise ValueError("chapter.body is empty; nothing to render")

    fm, body_no_fm = _strip_frontmatter(chapter.body)
    merged_fm = {**fm, **(chapter.frontmatter or {})}
    if chapter.title and "title" not in merged_fm:
        merged_fm["title"] = chapter.title

    blocks = _markdown_to_blocks(body_no_fm)
    doc: TiptapDoc = {
        "type": "doc",
        "attrs": {"chapter_id": chapter.chapter_id},
        "content": blocks,
    }
    if merged_fm:
        doc["attrs"]["frontmatter"] = merged_fm  # type: ignore[index]

    # ensure doc is never empty (would be invalid for Tiptap)
    if not doc["content"]:
        doc["content"] = [{"type": "paragraph", "content": [{"type": "text", "text": ""}]}]

    target = Path(output_path) if output_path else Path(f"{chapter.chapter_id}.tiptap.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(target.resolve())
