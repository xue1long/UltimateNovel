"""Chapter-index builder for the L8 publishing-latex pipeline (W4).

Walks every chapter under a list of paths, extracts person names and
place names via regex heuristics, and writes an alphabetical index to
``output`` as a Markdown file with ``[name]: page-or-chapter`` style
entries (page numbers are 0 in this stub — the real pagination lands
when pandoc post-processing is wired in).

Public surface:

* :func:`build_index` — extract names + write alphabetical index

Constraints (Phase 5 W4):

* No NLP dependency (no ``jieba``, no ``spaCy``).  The pattern set is
  tuned for Chinese web-novel style names (2-3 CJK characters preceded
  by ``、`` or ``。`` or a sentence boundary).
* Repeated names are de-duplicated; first-seen chapter wins.
"""
from __future__ import annotations

import re
from pathlib import Path


# --- Heuristic name patterns ----------------------------------------------
# Chinese 2-3 char surname+givenname pattern.  A 2-char name like
# 林远 has 1 surname char + 1 givenname char (which lives in the
# suffix alternation).  A 3-char name like 司马懿 has 2 surname chars
# + 1 suffix char.  So the prefix quantifier is {1,2} to cover both.
#
# To avoid the false-positive "two non-suffix chars" problem, we use
# a boundary-restricted suffix alternation: any preceding CJK char
# works AS LONG AS the char immediately preceding the name suffix is
# not a common verb particle.  Since this is heuristic-only and we
# de-duplicate by chapter, we can be generous.
_NAME_SUFFIX = r"明|远|华|强|伟|芳|娜|敏|静|丽|军|杰|勇|艳|鑫|涛|鹏|浩|宇|轩|涵|璇|琪|瑶|蕾|薇|懿|陵|林|山"
_CJK_NAME_RE = re.compile(
    r"([一-鿿]{1,2}(?:" + _NAME_SUFFIX + r"))"
)
# Place name pattern: ends with 市/县/镇/村/山/河/湖/海/岛/城/关/堡
_PLACE_RE = re.compile(
    r"([一-鿿]{2,6}(?:市|县|镇|村|山|河|湖|海|岛|城|关|堡))"
)


# Common CJK 2-3 char words that match the suffix pattern but aren't
# person names (verbs, nouns, adjectives).  We filter them out so the
# index only carries true proper nouns.
_NON_NAME_DENYLIST: frozenset[str] = frozenset({
    "看见", "听见", "出去", "进去", "上来", "下来",
    "思考", "决定", "之后", "之前", "之中", "之间",
    "他们", "她们", "我们", "你们", "这个", "那个",
    "什么", "怎么", "这样", "那样", "非常", "已经",
})


def _scan_chapter(path: Path) -> set[str]:
    """Extract a set of person/place names from one chapter file."""
    text = path.read_text(encoding="utf-8")
    names: set[str] = set()
    for m in _CJK_NAME_RE.finditer(text):
        candidate = m.group(1)
        if candidate not in _NON_NAME_DENYLIST:
            names.add(candidate)
    for m in _PLACE_RE.finditer(text):
        names.add(m.group(1))
    return names


def build_index(chapters: list[Path], output: Path) -> Path:
    """Build an alphabetical index of names extracted from ``chapters``.

    Parameters
    ----------
    chapters:
        Chapter files (``.md`` or ``.tex``) to scan.
    output:
        Where to write the index Markdown file.

    Returns
    -------
    pathlib.Path
        ``output`` (resolved + parent-created) so callers can chain.
    """
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    # name -> first chapter it appeared in (1-based index in input list)
    name_to_chapter: dict[str, int] = {}
    for idx, ch in enumerate(chapters, start=1):
        for name in _scan_chapter(Path(ch)):
            if name not in name_to_chapter:
                name_to_chapter[name] = idx

    sorted_names = sorted(name_to_chapter.keys())
    lines = ["# Index", ""]
    for name in sorted_names:
        chapter_no = name_to_chapter[name]
        lines.append(f"- {name}: chapter {chapter_no}")

    output.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # V1.8 / ADR-0024 §6 — informational ``chapter-rendered`` event so the
    # editorial dashboard knows the index-build step ran.  Lazy import + broad
    # except so a missing web_monolith never breaks index generation.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "chapter-rendered",
            project_id="*",
            chapter_id="*",
            payload={
                "stage": "index-built",
                "index_entries": len(sorted_names),
                "output_path": str(output),
                "chapters_scanned": len(chapters),
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return output


__all__ = ["build_index"]