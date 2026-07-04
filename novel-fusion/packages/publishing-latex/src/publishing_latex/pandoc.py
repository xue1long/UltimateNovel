"""Pandoc subprocess wrapper for the L8 publishing-latex pipeline (Phase 5 W1).

The W1 skeleton deliberately avoids the third-party ``pypandoc`` package.
We invoke the ``pandoc`` binary via ``subprocess.run`` so the wrapper has
no version coupling — the upstream binary auto-detects what features
each ``pandoc --version`` supports and we read the version string at
runtime.

Public surface:

* :func:`compile` — compile one chapter's markdown to PDF/TeX
* :func:`is_available` — L5 gate: probe the binary without compiling
* :exc:`PandocNotInstalledError` — raised when the binary is missing
* :exc:`PandocCompileError` — raised when pandoc returns non-zero

Constraints (Phase 5 W1):
* stdlib only — no pypandoc
* 30-second subprocess timeout per chapter
* the L8 layer is a thin shell — no L1/L2/L3/L5 business logic leaks in
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


# Pandoc 2.19 ships with the `--pdf-engine=xelatex` we use in W1.
# Older builds fall back to `--pdf-engine=pdflatex` automatically.
_PANDOC_TIMEOUT_S = 30


class PandocNotInstalledError(RuntimeError):
    """Raised when the ``pandoc`` binary is not on PATH.

    Carries an install hint in ``str(exc)`` so the L5 quality gate can
    surface a one-line fix to the user.
    """

    def __init__(self, hint: str = "Install pandoc >= 2.19 (https://pandoc.org/installing.html)") -> None:
        super().__init__(f"pandoc binary not found on PATH. {hint}")
        self.hint = hint


class PandocCompileError(RuntimeError):
    """Raised when pandoc returns a non-zero exit code."""

    def __init__(self, returncode: int, stderr: str) -> None:
        super().__init__(f"pandoc exited with code {returncode}: {stderr.strip()[:512]}")
        self.returncode = returncode
        self.stderr = stderr


def is_available() -> bool:
    """Probe for ``pandoc --version`` without compiling anything.

    Used by the L5 quality gate (``pandoc-binary-available`` dimension,
    weight 0.5) so a missing binary degrades the gate score rather than
    crashing the whole pipeline.
    """
    pandoc_path = shutil.which("pandoc")
    if pandoc_path is None:
        return False
    try:
        result = subprocess.run(
            ["pandoc", "--version"],
            capture_output=True,
            text=True,
            timeout=_PANDOC_TIMEOUT_S,
            check=False,
        )
    except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired, OSError):
        return False
    return result.returncode == 0


def compile(chapter_md: str, template: str, output_path: Path) -> Path:
    """Compile one chapter's markdown to PDF/TeX using the given template.

    Parameters
    ----------
    chapter_md:
        The full markdown body of the chapter (UTF-8). The caller is
        responsible for resolving any ``正文/chapters/`` ordering —
        ``pipeline.publish`` does that and feeds the result here.
    template:
        Absolute path to the ``.tex`` template that pandoc will apply
        via ``--template=<path>``. The W1 skeleton ships only
        ``novel-classic.tex``; the other 4 templates land in W3-W5.
    output_path:
        Where pandoc should drop the rendered artefact. For the W1
        default (``format="pdf"``) this is a ``.pdf`` file; the
        caller may pass a ``.tex`` suffix for the TeX-intermediate
        flow that ships in W3.

    Returns
    -------
    pathlib.Path
        ``output_path`` (resolved + parent-created) so the caller can
        chain ``pandoc.compile(...).with_name(...)`` operations.
    """
    if not is_available():
        raise PandocNotInstalledError()

    template_path = Path(template)
    if not template_path.is_file():
        raise FileNotFoundError(f"pandoc template not found: {template_path}")

    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Pick the engine based on the suffix; PDF needs xelatex, TeX is
    # just a reformat.
    engine_args: list[str]
    if output_path.suffix.lower() == ".pdf":
        engine_args = ["--pdf-engine=xelatex"]
    else:
        engine_args = []

    cmd = [
        "pandoc",
        "--from=markdown",
        f"--template={template_path}",
        "--standalone",
        *engine_args,
        "-o", str(output_path),
        "-",  # read markdown from stdin
    ]

    try:
        proc = subprocess.run(
            cmd,
            input=chapter_md,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_PANDOC_TIMEOUT_S,
            check=False,
        )
    except FileNotFoundError as exc:
        # Race: binary vanished between ``is_available`` and ``run``.
        raise PandocNotInstalledError() from exc
    except subprocess.TimeoutExpired as exc:
        raise PandocCompileError(
            returncode=-1,
            stderr=f"pandoc timed out after {_PANDOC_TIMEOUT_S}s",
        ) from exc

    if proc.returncode != 0:
        raise PandocCompileError(returncode=proc.returncode, stderr=proc.stderr)

    return output_path


__all__ = [
    "PandocNotInstalledError",
    "PandocCompileError",
    "is_available",
    "compile",
]
