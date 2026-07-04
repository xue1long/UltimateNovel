"""Multi-volume stitcher for the L8 publishing-latex pipeline (W4).

A novel-fusion project may grow to 30+ chapters; some publishers want
the output split into ``Volume 1: 开篇`` / ``Volume 2: 冲突`` /
``Volume 3: 终章`` PDFs.  This module reads the chapter list from
``<project>/正文/chapters/`` (the V1.6 L2 persistent adapter writes
here — see ``memory_pkg.upsert_chapter``) and partitions it according
to ``volume_specs``.

Public surface:

* :func:`multi_volume_publish` — split & render N volumes
* :exc:`VolumeSpecError` — malformed ``volume_specs`` payload

Constraints (Phase 5 W4):

* ``volume_specs`` is a ``list[dict]`` with ``volume_name``,
  ``start_chapter``, ``end_chapter`` keys; ``start_chapter`` and
  ``end_chapter`` are 1-based chapter indices.
* Each chapter index may only belong to one volume; overlapping specs
  raise ``VolumeSpecError``.
* Uses the W1 ``pandoc.compile`` (no new subprocess logic).
* Output: ``<project>/出版/multi/<volume_name>/<basename>.<ext>``
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .pandoc import compile, is_available, PandocNotInstalledError


@dataclass(frozen=True)
class VolumeSpec:
    """One volume in a multi-volume publication.

    Attributes
    ----------
    volume_name:
        Filename-safe name (e.g. ``"volume-1-opening"``).
    start_chapter:
        1-based inclusive lower bound of chapter indices.
    end_chapter:
        1-based inclusive upper bound of chapter indices.
    """

    volume_name: str
    start_chapter: int
    end_chapter: int


class VolumeSpecError(ValueError):
    """Raised when ``volume_specs`` is malformed (overlap, missing fields)."""


def _parse_specs(raw_specs: list[dict[str, int]]) -> list[VolumeSpec]:
    """Validate and coerce ``raw_specs`` to ``VolumeSpec`` instances.

    Overlapping ranges raise ``VolumeSpecError``; missing fields raise
    ``VolumeSpecError`` with a clear message naming the bad index.
    """
    parsed: list[VolumeSpec] = []
    for idx, raw in enumerate(raw_specs):
        try:
            name = raw["volume_name"]
            start = int(raw["start_chapter"])
            end = int(raw["end_chapter"])
        except KeyError as exc:
            raise VolumeSpecError(
                f"volume_specs[{idx}] missing required field: {exc.args[0]!r}"
            ) from exc
        if start < 1 or end < start:
            raise VolumeSpecError(
                f"volume_specs[{idx}] ({name!r}) has invalid range "
                f"{start}..{end}; start must be >= 1 and end >= start."
            )
        parsed.append(VolumeSpec(name, start, end))

    # Overlap detection — sort by start and walk.
    parsed.sort(key=lambda s: s.start_chapter)
    for prev, curr in zip(parsed, parsed[1:]):
        if curr.start_chapter <= prev.end_chapter:
            raise VolumeSpecError(
                f"volume_specs overlap: {prev.volume_name!r} (1..{prev.end_chapter}) "
                f"and {curr.volume_name!r} (1..{curr.end_chapter})."
            )
    return parsed


def _list_chapters(project_root: Path) -> list[Path]:
    """Return all chapter markdown files under ``<project>/正文/chapters/``."""
    chapters_dir = project_root / "正文" / "chapters"
    if not chapters_dir.is_dir():
        raise FileNotFoundError(
            f"Chapters directory not found: {chapters_dir}. "
            "Run the L2 memory adapter's upsert_chapter() first."
        )
    return sorted(p for p in chapters_dir.iterdir() if p.suffix.lower() == ".md")


def multi_volume_publish(
    project_root: Path,
    volume_specs: list[dict[str, int]],
    format: Literal["pdf", "tex"] = "pdf",
    template_name: str = "novel-classic.tex",
) -> list[Path]:
    """Split a project into N volumes and render each one.

    Parameters
    ----------
    project_root:
        Root of the novel-fusion project (must contain ``正文/chapters/``).
    volume_specs:
        ``list[dict]`` with ``volume_name``, ``start_chapter``,
        ``end_chapter`` keys.  1-based chapter indices.
    format:
        Output format — ``"pdf"`` (default) or ``"tex"`` (intermediate).
    template_name:
        Which ``.tex`` template to apply to each chapter.

    Returns
    -------
    list[pathlib.Path]
        One path per volume, pointing at
        ``<project>/出版/multi/<volume_name>/`` directories.  Order
        matches ``volume_specs`` order after sort-by-start.

    Raises
    ------
    VolumeSpecError
        If specs overlap or any field is invalid.
    FileNotFoundError
        If ``正文/chapters/`` is missing.
    PandocNotInstalledError
        If pandoc is missing and the caller didn't pre-flight via
        ``is_available()``.
    """
    project_root = Path(project_root).resolve()
    specs = _parse_specs(volume_specs)
    chapters = _list_chapters(project_root)

    if not is_available():
        raise PandocNotInstalledError()

    package_root = Path(__file__).resolve().parents[2]
    template = package_root / "templates" / template_name
    if not template.is_file():
        raise FileNotFoundError(f"template not found: {template}")

    extension = "pdf" if format == "pdf" else "tex"
    base_out = project_root / "出版" / "multi"
    base_out.mkdir(parents=True, exist_ok=True)

    output_paths: list[Path] = []
    for spec in specs:
        vol_dir = base_out / spec.volume_name
        vol_dir.mkdir(parents=True, exist_ok=True)
        # 1-based inclusive slicing; clamp to actual chapter count.
        slice_ = chapters[spec.start_chapter - 1 : spec.end_chapter]
        for chapter_path in slice_:
            chapter_md = chapter_path.read_text(encoding="utf-8")
            out_file = vol_dir / f"{chapter_path.stem}.{extension}"
            compile(
                chapter_md=chapter_md,
                template=str(template),
                output_path=out_file,
            )
        output_paths.append(vol_dir)

    # V1.8 / ADR-0024 §6 — emit one ``pdf-exported`` per volume so the
    # dashboard can show per-volume progress.  Lazy import + broad except
    # so a missing web_monolith never breaks the multi-volume run.
    try:
        from web_monolith.ws import emit_publishing_event
        for spec, vol_dir in zip(specs, output_paths):
            emit_publishing_event(
                "pdf-exported",
                project_id=project_root.name,
                chapter_id=spec.volume_name,
                payload={
                    "volume_count": len(specs),
                    "output_dir": str(vol_dir),
                    "volume_name": spec.volume_name,
                    "total_chapters": len(chapters),
                    "chapters_in_volume": spec.end_chapter - spec.start_chapter + 1,
                },
            )
    except Exception:  # noqa: BLE001
        pass

    return output_paths


__all__ = [
    "VolumeSpec",
    "VolumeSpecError",
    "multi_volume_publish",
]