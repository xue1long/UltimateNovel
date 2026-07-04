"""End-to-end publishing pipeline for L8 publishing-latex (Phase 5 W1).

This module orchestrates the W1 workflow:

1. Read every chapter from ``<project>/正文/chapters/`` (the L2
   persistent adapter writes here — see V1.6 ``memory_pkg``).
2. Apply the W1 default template (``novel-classic.tex``) to each one.
3. Render each chapter to ``<project>/出版/<format>/<basename>.<ext>``.
4. Return the output directory so the L7 web-monolith (or the new
   L8 ``publishing-latex`` MCP tool in W3) can hand the path back to
   the caller.

W1 ships the ``pdf`` format only; the ``tex`` intermediate format
arrives in W3 alongside the multi-volume stitcher. The CLI entry
point ``main()`` is wired to ``[project.scripts] novel-fusion-latex``
in ``pyproject.toml``.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Literal

from .pandoc import compile, is_available, PandocNotInstalledError


# W1 default: the memoir-style template ships in this package's
# ``templates/`` directory. W3-W5 will register the other four here.
_DEFAULT_TEMPLATE_NAME = "novel-classic.tex"
# ``parents[2]`` walks up from
# ``packages/publishing-latex/src/publishing_latex/pipeline.py`` to
# ``packages/publishing-latex/`` (the package root that owns the
# ``templates/`` directory).
_PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _resolve_template(name: str = _DEFAULT_TEMPLATE_NAME) -> Path:
    """Resolve a template name (e.g. ``novel-classic.tex``) to an absolute path."""
    candidate = _PACKAGE_ROOT / "templates" / name
    if not candidate.is_file():
        raise FileNotFoundError(
            f"Template {name!r} not found at {candidate}. "
            "W1 only ships novel-classic.tex; the other 4 land in W3-W5."
        )
    return candidate


def _list_chapters(project_root: Path) -> list[Path]:
    """Return all chapter markdown files under ``<project>/正文/chapters/``.

    Sorted lexicographically so the L3 workflow's commit order is
    preserved (V1.6 names chapters ``01-开篇.md`` / ``02-冲突.md`` / ...).
    Files without ``.md`` are skipped so ``.DS_Store`` and friends
    don't poison the run.
    """
    chapters_dir = project_root / "正文" / "chapters"
    if not chapters_dir.is_dir():
        raise FileNotFoundError(
            f"Chapters directory not found: {chapters_dir}. "
            "Run the L2 memory adapter's upsert_chapter() first."
        )
    return sorted(p for p in chapters_dir.iterdir() if p.suffix.lower() == ".md")


def publish(
    project_root: Path,
    format: Literal["pdf", "tex"] = "pdf",
) -> Path:
    """Render every chapter of ``project_root`` and return the output directory.

    Parameters
    ----------
    project_root:
        Root of the novel-fusion project (must contain ``正文/chapters/``).
    format:
        ``"pdf"`` (default, W1) writes ``.pdf`` files via xelatex.
        ``"tex"`` (W3+) writes ``.tex`` intermediates for debugging /
        downstream multi-volume stitching.

    Returns
    -------
    pathlib.Path
        ``<project>/出版/<format>/`` — created if missing.
    """
    project_root = Path(project_root).resolve()
    template = _resolve_template()
    output_dir = project_root / "出版" / format
    output_dir.mkdir(parents=True, exist_ok=True)

    extension = "pdf" if format == "pdf" else "tex"

    # V1.9 / ADR-0026 — wrap the compile loop with a wall-clock histogram
    # so the Grafana "Publishing Pipeline P95 Duration" panel has data
    # to graph.  Failure is recorded with success="false" so the
    # ``PublishingPipelineFailure`` alert can fire.
    pipeline_t0 = time.monotonic()
    success = False
    try:
        chapter_paths = _list_chapters(project_root)
        for chapter_path in chapter_paths:
            chapter_md = chapter_path.read_text(encoding="utf-8")
            out_file = output_dir / f"{chapter_path.stem}.{extension}"
            compile(
                chapter_md=chapter_md,
                template=str(template),
                output_path=out_file,
            )
        success = True
    finally:
        try:
            from web_monolith.observability import (
                record_publishing_duration,
                record_publishing_event,
            )
            kind = "pdf" if format == "pdf" else "tex"
            record_publishing_duration(
                kind=kind, package="publishing-latex",
                seconds=max(0.0, time.monotonic() - pipeline_t0),
            )
            record_publishing_event(
                kind=kind, package="publishing-latex",
                success=success,
            )
        except Exception:  # noqa: BLE001 — metric failure never breaks the pipeline
            pass

    # V1.8 / ADR-0024 §6 — emit ``pdf-exported`` so the editorial dashboard
    # shows live progress.  ``emit_publishing_event`` is a no-op when
    # web_monolith.ws isn't on sys.path (publishing package used standalone).
    try:
        from web_monolith.ws import emit_publishing_event
        emit_publishing_event(
            "pdf-exported",
            project_id=project_root.name,
            chapter_id="*",
            payload={
                "volume_count": 1,
                "output_dir": str(output_dir),
                "total_chapters": len(chapter_paths),
            },
        )
    except Exception:  # noqa: BLE001 — WS event MUST NOT break the pipeline
        pass

    return output_dir


def main(argv: list[str] | None = None) -> int:
    """Console entry point — wired to ``novel-fusion-latex`` via pyproject."""
    parser = argparse.ArgumentParser(
        prog="novel-fusion-latex",
        description="Render a novel-fusion project's chapters to PDF/TeX (L8 publishing-latex).",
    )
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="Root of the novel-fusion project (must contain 正文/chapters/).",
    )
    parser.add_argument(
        "--format",
        choices=["pdf", "tex"],
        default="pdf",
        help="Output format (default: pdf). 'tex' is W3+.",
    )

    args = parser.parse_args(argv)

    if not is_available():
        print(
            "ERROR: pandoc binary not found on PATH. "
            "Install pandoc >= 2.19 (https://pandoc.org/installing.html).",
            file=sys.stderr,
        )
        return 2

    try:
        output_dir = publish(args.project, format=args.format)  # type: ignore[arg-type]
    except PandocNotInstalledError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3

    print(str(output_dir))
    return 0


__all__ = ["publish", "main"]
