"""Build the novel-fusion single-binary distribution (Phase 4 W5–W6).

Wraps PyInstaller with the right arguments so the frozen executable
contains:

* the FastAPI app (``web_monolith``),
* the L1 / L2 / L3 / L5 adapter packages it imports lazily,
* the pre-built Vue 3 frontend ``dist/``,
* the ``web_monolith`` ``fusion-manifest.json`` (forensic breadcrumb).

Usage::

    cd novel-fusion
    python scripts/build_binary.py            # uses default name
    python scripts/build_binary.py --debug    # keep .spec / dist/ for inspection

Output::

    novel-fusion/dist/novel-fusion-<version>-<platform>.{exe,bin}

The resulting file is self-contained — no Python install, no node,
no wheels folder.  Double-clicking on Windows opens the user's default
browser at ``http://127.0.0.1:8765/`` after a 2-second warm-up.
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

# --------------------------------------------------------------------------- #
# Anchor paths — resolved relative to this file so the script works from any CWD.
# --------------------------------------------------------------------------- #
NOVEL_FUSION_ROOT = Path(__file__).resolve().parents[1]
WEB_MONOLITH = NOVEL_FUSION_ROOT / "packages" / "web-monolith"
FRONTEND_DIR = WEB_MONOLITH / "frontend"
FRONTEND_DIST = FRONTEND_DIR / "dist"
ENTRY_SCRIPT = WEB_MONOLITH / "web_monolith_entry.py"
MANIFEST = WEB_MONOLITH / "fusion-manifest.json"
DEFAULT_DIST = NOVEL_FUSION_ROOT / "dist"


def _platform_tag() -> str:
    """Return a short ``win-amd64`` / ``linux-x86_64`` tag for the binary suffix."""
    system = platform.system().lower()
    machine = platform.machine().lower()
    if machine in {"amd64", "x86_64"}:
        arch = "amd64"
    elif machine in {"arm64", "aarch64"}:
        arch = "arm64"
    else:
        arch = machine or "unknown"
    if system == "windows":
        return f"win-{arch}"
    if system == "linux":
        return f"linux-{arch}"
    if system == "darwin":
        return f"macos-{arch}"
    return f"{system}-{arch}"


def _app_version() -> str:
    """Read ``APP_VERSION`` from ``web_monolith.main`` without importing it.

    Falls back to ``0.1.0a1`` if the source string is not found.  We
    intentionally avoid importing the package because that pulls in
    FastAPI which is exactly what the build script does not want to
    initialise twice in some Windows venv layouts.
    """
    main_py = WEB_MONOLITH / "src" / "web_monolith" / "main.py"
    if main_py.is_file():
        for line in main_py.read_text(encoding="utf-8").splitlines():
            if line.startswith("APP_VERSION"):
                # e.g. APP_VERSION = "0.1.0a1"
                _, _, rhs = line.partition("=")
                return rhs.strip().strip('"').strip("'")
    return "0.1.0a1"


def ensure_frontend_built(force: bool = False) -> None:
    """Make sure ``frontend/dist/index.html`` exists; build via npm if not.

    The placeholder ``dist/index.html`` that lives in the repo for
    fresh-checkout convenience is NOT a Vite output (it has no ``<script>``
    tag pointing at the bundled assets), so we treat ``<title>`` as a
    heuristic: real Vite builds always inject the hashed JS/CSS.
    """
    if not FRONTEND_DIST.is_dir():
        FRONTEND_DIST.mkdir(parents=True, exist_ok=True)

    index_html = FRONTEND_DIST / "index.html"
    if force or not index_html.is_file() or "/assets/" not in index_html.read_text(
        encoding="utf-8", errors="ignore"
    ):
        print("[build_binary] frontend dist/ missing or stale — running npm run build")
        if not shutil.which("npm"):
            raise RuntimeError(
                "npm is required to build the Vue frontend but was not found on PATH"
            )
        subprocess.run(
            ["npm", "run", "build"],
            cwd=FRONTEND_DIR,
            check=True,
            shell=sys.platform.startswith("win"),
        )
        print("[build_binary] npm run build OK")
    else:
        print(f"[build_binary] frontend dist/ already present at {FRONTEND_DIST}")


def build() -> Path:
    """Invoke PyInstaller with the canonical argument set; return binary path."""
    import PyInstaller  # noqa: F401  — check presence before subprocess call

    pyinstaller_bin = "pyinstaller"
    if not shutil.which(pyinstaller_bin):
        # Windows: the script lives in C:\Python312\Scripts\ which is off PATH by default.
        candidates = list(Path(sys.prefix).glob("Scripts/pyinstaller*"))
        if not candidates:
            raise RuntimeError("pyinstaller CLI not found; run `pip install pyinstaller`")
        pyinstaller_bin = str(candidates[0])

    # PyInstaller expects POSIX-style separators on Windows for --add-data.
    add_data = [
        f"{FRONTEND_DIST}{os_sep()}web_monolith/frontend/dist",
        f"{MANIFEST}{os_sep()}web_monolith",
        f"{NOVEL_FUSION_ROOT / 'packages'}{os_sep()}packages",
    ]

    args: list[str] = [
        pyinstaller_bin,
        "--onefile",
        "--name",
        "novel-fusion",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(DEFAULT_DIST),
        "--workpath",
        str(DEFAULT_DIST / "_pyi-build"),
        "--specpath",
        str(DEFAULT_DIST / "_pyi-spec"),
        "--add-data",
        add_data[0],
        "--add-data",
        add_data[1],
        "--add-data",
        add_data[2],
    ]
    # Hidden imports — uvicorn dynamically loads its loop/protocol modules.
    for mod in (
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
    ):
        args.extend(["--hidden-import", mod])

    args.append(str(ENTRY_SCRIPT))
    print(f"[build_binary] cmd: {' '.join(args)}")
    subprocess.run(args, check=True)

    suffix = ".exe" if sys.platform.startswith("win") else ""
    raw = DEFAULT_DIST / f"novel-fusion{suffix}"
    if not raw.is_file():
        raise RuntimeError(f"PyInstaller did not produce {raw}")
    versioned = DEFAULT_DIST / f"novel-fusion-{_app_version()}-{_platform_tag()}{suffix}"
    shutil.copy2(raw, versioned)
    print(f"[build_binary] binary: {versioned}")
    return versioned


def os_sep() -> str:
    """Return the PyInstaller ``--add-data`` separator for this OS."""
    return ";" if sys.platform.startswith("win") else ":"


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Build the novel-fusion single-binary")
    parser.add_argument("--no-build-frontend", action="store_true",
                        help="Skip the npm build even if dist/ looks stale")
    parser.add_argument("--force-frontend-build", action="store_true",
                        help="Re-run `npm run build` unconditionally")
    parser.add_argument("--debug", action="store_true",
                        help="Keep PyInstaller intermediate files for inspection")
    args = parser.parse_args()

    started = time.time()
    print(f"[build_binary] root: {NOVEL_FUSION_ROOT}")
    print(f"[build_binary] python: {sys.version.split()[0]}")
    print(f"[build_binary] platform: {_platform_tag()}")

    if not args.no_build_frontend:
        ensure_frontend_built(force=args.force_frontend_build)

    DEFAULT_DIST.mkdir(parents=True, exist_ok=True)
    binary = build()

    size_mb = binary.stat().st_size / (1024 * 1024)
    elapsed = time.time() - started
    print(f"[build_binary] done in {elapsed:.1f}s — {size_mb:.1f} MB at {binary}")
    if not args.debug:
        for tmp in (DEFAULT_DIST / "_pyi-build", DEFAULT_DIST / "_pyi-spec"):
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())