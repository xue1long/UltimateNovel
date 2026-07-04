"""Bibliography resolver for the L8 publishing-latex pipeline (W4).

Reads a BibTeX ``.bib`` file and returns a ``{citation_key: formatted}``
mapping that the academic-paper template can inject at compile time.
We try ``pybtex`` first (more correct parsing) and fall back to a
hand-rolled regex parser when ``pybtex`` isn't installed — keeping
the install footprint tight.

Public surface:

* :func:`resolve_bibliography` — read + format a ``.bib`` file
* :exc:`BibParseError` — malformed BibTeX entry

Constraints (Phase 5 W4):

* No hard dependency on ``pybtex`` — ``pip install pybtex`` upgrades
  the resolver but the regex fallback always works.
* Returns a plain ``dict[str, str]``; missing keys are NOT an error
  (caller may pass citation keys that the .bib doesn't carry).
"""
from __future__ import annotations

import re
from pathlib import Path

try:  # pybtex is OPTIONAL
    from pybtex.database.input import bibtex as _pybtex_parser  # type: ignore
    _HAS_PYBTEX = True
except Exception:  # ImportError or any backend init failure
    _pybtex_parser = None  # type: ignore
    _HAS_PYBTEX = False


class BibParseError(ValueError):
    """Raised when the .bib file is structurally malformed."""


# --- Regex fallback ------------------------------------------------------
# Match one BibTeX entry:  @type{key, field = {value}, ... }
_ENTRY_RE = re.compile(
    r"@(?P<type>\w+)\s*\{\s*(?P<key>[^,\s]+)\s*,(?P<body>.*?)\n\s*\}",
    re.DOTALL,
)
_FIELD_RE = re.compile(
    r"(?P<name>\w+)\s*=\s*[\"{](?P<value>[^}\"]*)[\"}]",
    re.DOTALL,
)


def _format_entry(entry_type: str, key: str, fields: dict[str, str]) -> str:
    """Render one parsed entry as ``Author, ``Title``, Publisher, Year.``."""
    author = fields.get("author", "Unknown")
    title = fields.get("title", fields.get("booktitle", "Untitled"))
    year = fields.get("year", "n.d.")
    publisher = fields.get("publisher", fields.get("journal", ""))
    parts = [f"{author},", f"``{title}'',"]
    if publisher:
        parts.append(f"{publisher},")
    parts.append(f"{year}.")
    return " ".join(parts)


def _parse_with_regex(bib_text: str) -> dict[str, str]:
    """Hand-rolled BibTeX parser — good enough for our W4 fixture."""
    out: dict[str, str] = {}
    for match in _ENTRY_RE.finditer(bib_text):
        etype = match.group("type").lower()
        key = match.group("key").strip()
        body = match.group("body")
        fields: dict[str, str] = {}
        for fmatch in _FIELD_RE.finditer(body):
            fields[fmatch.group("name").lower()] = fmatch.group("value").strip()
        out[key] = _format_entry(etype, key, fields)
    return out


def resolve_bibliography(
    bib_path: str | Path,
    citations: list[str] | None = None,
) -> dict[str, str]:
    """Resolve citation keys against a ``.bib`` file.

    Parameters
    ----------
    bib_path:
        Path to the ``.bib`` file (UTF-8).
    citations:
        Optional list of citation keys to restrict the output to.
        When ``None``, every entry in the .bib is returned.

    Returns
    -------
    dict[str, str]
        ``{citation_key: formatted_reference}``.  Missing keys are
        silently omitted — the caller decides whether that's an error.

    Raises
    ------
    FileNotFoundError
        If ``bib_path`` doesn't exist.
    BibParseError
        If the .bib is structurally malformed (no @-entries found AND
        we tried the regex fallback).
    """
    bib_path = Path(bib_path)
    if not bib_path.is_file():
        raise FileNotFoundError(f"bibliography not found: {bib_path}")
    text = bib_path.read_text(encoding="utf-8")

    if _HAS_PYBTEX and _pybtex_parser is not None:
        # pybtex returns a BibliographyData object with .entries.
        try:
            data = _pybtex_parser.parse_string(text)
            full: dict[str, str] = {}
            for key, entry in data.entries.items():
                fields = entry.fields
                author = " and ".join(str(p) for p in entry.persons.get("author", []))
                title = fields.get("title", "")
                year = fields.get("year", "n.d.")
                publisher = fields.get("publisher", fields.get("journal", ""))
                parts = [f"{author},", f"``{title}'',"]
                if publisher:
                    parts.append(f"{publisher},")
                parts.append(f"{year}.")
                full[key] = " ".join(parts)
        except Exception as exc:  # noqa: BLE001 — pybtex raises bare Exception
            raise BibParseError(f"pybtex failed to parse {bib_path}: {exc}") from exc
    else:
        full = _parse_with_regex(text)
        if not full:
            raise BibParseError(
                f"no BibTeX entries found in {bib_path}; check the file syntax."
            )

    if citations is None:
        out = full
    else:
        out = {k: v for k, v in full.items() if k in citations}

    # V1.8 / ADR-0024 §6 — informational ``chapter-rendered`` event so the
    # editorial dashboard knows the .bib resolution step ran.  Lazy import
    # + broad except so a missing web_monolith never breaks bib resolution.
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "chapter-rendered",
            project_id="*",
            chapter_id="*",
            payload={
                "stage": "bibliography-resolved",
                "citation_count": len(out),
                "bib_path": str(bib_path),
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return out


__all__ = [
    "BibParseError",
    "resolve_bibliography",
]