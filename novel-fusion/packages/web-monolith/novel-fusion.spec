# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — Phase 4 W6 (ADR-0022 §6.3 single-binary delivery).
#
# Build (run from monorepo root):
#
#     cd /c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio
#     pyinstaller --clean \
#         --workpath build/pyi \
#         --distpath dist/pyi \
#         novel-fusion/packages/web-monolith/novel-fusion.spec
#
# Result:
#
#     dist/pyi/novel-fusion(.exe)        # single-file, ~30 MB on Linux
#                                        #                       ~45 MB on Windows
#
# Acceptance gate ADR-0022 §9 #4: ``pyinstaller_smoke`` — startup ≤ 5s.
#
# Safety guard — ADR-0022 §7 R3: ``core_body`` MUST NOT be packed into
# the binary.  We enforce this via an ``excludes`` list (skill-evolution
# runtime is never an explicit dep of web_monolith; if it sneaks in via
# the editable-install shim, PyInstaller would still exclude it) AND
# via a runtime audit script (``scripts/audit_core_body.py``) that
# verifies byte-level isolation after build.

from pathlib import Path
import os

# -- Paths --------------------------------------------------------------
# PyInstaller provides the absolute path to the spec file via the
# global ``SPEC`` (set by the bootloader before executing the spec).
# We use that to anchor all relative paths so ``pyinstaller spec.spec``
# works from any cwd.
SPEC_DIR = Path(SPEC).resolve().parent
PACKAGE_ROOT = SPEC_DIR
FRONTEND_DIST = SPEC_DIR / "frontend" / "dist"

# -- Analysis ------------------------------------------------------------
# Entry point: ``web_monolith.main:app`` (Phase 4 W5 added the
# module-level alias specifically so uvicorn-style ``module:attr``
# references work; PyInstaller's bootloader uses the same convention).
block_cipher = None

a = Analysis(
    ["src/web_monolith/__main__.py"],
    pathex=[str(PACKAGE_ROOT / "src")],
    binaries=[],
    datas=[
        # Frontend bundle ships inside the binary so the PyInstaller
        # bootloader exposes it under sys._MEIPASS at runtime.
        # ``get_bundle_path`` already resolves that path (Phase 4 W3).
        (str(FRONTEND_DIST), "frontend/dist"),
    ],
    hiddenimports=[
        # Sibling packages imported lazily at runtime; PyInstaller can't
        # see them through static analysis.
        "web_monolith",
        "agent_pool",
        "memory_pkg",
        "workflow_pkg",
        "quality_gate",
        "llm_adapter",
        # FastAPI / Starlette bits that PyInstaller occasionally misses.
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        # WebSocket protocol specifics for starlette.
        "starlette.middleware.cors",
        "starlette.responses",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # ADR-0022 §7 R3 — core_body must NEVER be packed into the
        # binary.  The web_monolith package does NOT depend on the
        # skill-evolution-studio runtime; if a transitive dep pulls it
        # in, exclude it.
        "skill_evolution_studio",
        "skill_evolution_executor",
        "skill_evolution_judge",
        "skill_evolution_monitor",
        "skill_evolution_analyzer",
        "skill_evolution_auditor",
        "skill_evolution_orchestrator",
        "skill_evolution_fusion",
        "skill_evolution_refine",
        "skill_evolution_workflow",
        "skill_evolution_clarifier",
        "skill_evolution_skillsmith",
        "skill_evolution_trainer",
        # Build / test deps we don't want to ship.
        "pytest",
        "pytest_asyncio",
        "ruff",
        "mypy",
        "black",
        # PyInstaller itself.
        "PyInstaller",
        # Heavy scientific stack we never use (huge size impact).
        "numpy",
        "pandas",
        "scipy",
        "matplotlib",
        "torch",
        "tensorflow",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="novel-fusion",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,                # compress — see ADR-0022 §7 R2
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,            # W6 ships a console binary; W7 may flip to GUI
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)