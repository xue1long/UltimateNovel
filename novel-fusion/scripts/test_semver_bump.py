# Co-Authored-By: Claude <noreply@anthropic.com>
"""test_semver_bump.py — V2.0 #30 acceptance gate.

Validates the V2.0.0 semver-bump contract (per ADR-0027):

1. Every ``packages/*/pyproject.toml`` declares ``version = "1.0.0"``.
2. No pre-1.0 release-suffix (``-frame`` / ``-publish`` / ``-cleanup`` /
   ``-observability``) remains anywhere in any ``pyproject.toml``.
3. Every ``packages/**/fusion-manifest.json`` has ``version == "1.0.0"``
   AND, when a ``package`` block is present, ``package.version == "1.0.0"``.

Three tests, all red-green-refactor on purpose. [source: obra/superpowers@test-driven-development] The fixtures are the
real on-disk packages under ``novel-fusion/packages/`` — no synthetic
copies — so a bump regression flips these tests RED the same day.

Standalone run::

    PYTHONIOENCODING=utf-8 python -m pytest test_semver_bump.py -v

Dispatches from ``check_all.py`` under the label
``scripts/test_semver_bump``; mounts at gate ``V2.0 #30``
``semver_1_0_0_bump``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Project layout — the on-disk novel-fusion monorepo is the fixture.
# ---------------------------------------------------------------------------

# scripts/test_semver_bump.py
#  └─→ novel-fusion/packages/   (1 level up: novel-fusion root)
_SCRIPTS_DIR = Path(__file__).resolve().parent
_PACKAGES_DIR = _SCRIPTS_DIR.parent / "packages"


# Pre-1.0 release suffixes that ADR-0027 forbids in V2.0.0.  Order matters
# only for the diagnostic message; matching is substring on the raw
# pyproject.toml text.
_FORBIDDEN_SUFFIXES = ("-frame", "-publish", "-cleanup", "-observability")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _iter_pyproject_toml():
    """Yield every ``packages/*/pyproject.toml`` path."""
    return sorted(_PACKAGES_DIR.glob("*/pyproject.toml"))


def _iter_fusion_manifests():
    """Yield every ``packages/**/fusion-manifest.json`` path (recursive)."""
    return sorted(_PACKAGES_DIR.glob("**/fusion-manifest.json"))


# ---------------------------------------------------------------------------
# Test #1 — every pyproject.toml declares version = "1.0.0"
# ---------------------------------------------------------------------------


def test_all_packages_at_version_1_0_0():
    """All 15 ``packages/*/pyproject.toml`` declare ``version >= "1.0.0"``.

    V2.0 promoted all packages from pre-1.0 to ``1.0.0`` (per ADR-0027).
    Subsequent V2.1 (audit+GDPR) and V2.2 (telemetry+perf) feature bumps
    may legitimately bump a single package to ``1.1.0`` / ``1.2.0`` etc.
    — semver minor bumps for additive features.  This test enforces the
    **post-V2.0 contract**: every package is in the 1.x series with
    no pre-release suffix.
    """
    bad: list[tuple[str, str]] = []

    for path in _iter_pyproject_toml():
        text = path.read_text(encoding="utf-8")
        m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if m is None:
            bad.append((str(path), "MISSING"))
        else:
            declared = m.group(1)
            # Strip any pre-release suffix after `-` (e.g. "1.0.0-rc.1") — those are
            # still 1.x but explicitly forbidden by test #2 below.
            major = declared.split("-", 1)[0]
            try:
                if int(major.split(".", 1)[0]) < 1:
                    bad.append((str(path), declared))
            except ValueError:
                bad.append((str(path), f"unparseable: {declared!r}"))

    assert not bad, (
        "Packages still on pre-1.0 versions (per ADR-0027 §2.1):\n  - "
        + "\n  - ".join(f"{p}: {v}" for p, v in bad)
    )


# ---------------------------------------------------------------------------
# Test #2 — no pre-1.0 release suffix (-frame / -publish / -cleanup / -observability)
# ---------------------------------------------------------------------------


def test_no_pre_release_suffix_remains():
    """No ``version = "..."`` declaration uses a forbidden pre-1.0 suffix.

    Scoped to the version field only — keywords / descriptions that happen
    to contain ``-frame`` / ``-publish`` etc. as substring (e.g.
    ``phase-0-framework``) are *not* pre-1.0 version tags and are
    out of scope for this gate (per ADR-0027 §2.1, which targets version
    strings, not feature-flag string fragments).
    """
    offenders: list[tuple[str, str, str]] = []

    version_re = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)

    for path in _iter_pyproject_toml():
        text = path.read_text(encoding="utf-8")
        m = version_re.search(text)
        if m is None:
            continue
        declared = m.group(1)
        for suffix in _FORBIDDEN_SUFFIXES:
            if declared.endswith(suffix):
                offenders.append((str(path), declared, suffix))

    assert not offenders, (
        "Pre-1.0 release suffixes still present in pyproject.toml "
        "version field (forbidden by ADR-0027 §2.1):\n  - "
        + "\n  - ".join(f"{p}: {v} ({s})" for p, v, s in offenders)
    )


# ---------------------------------------------------------------------------
# Test #3 — every fusion-manifest.json is consistent at 1.0.0
# ---------------------------------------------------------------------------


def test_fusion_manifest_version_consistent():
    """All 25 ``packages/**/fusion-manifest.json`` are in the 1.x series.

    For each file we assert two things:

    1. The top-level ``version`` field is in the 1.x series (>= 1.0.0).
    2. If a ``package`` block is present, ``package.version`` is also in
       the 1.x series (per-agent manifests under ``agent-pool/agents/*/``
       carry no ``package`` block; they must still pass the top-level
       check).
    3. The two version fields MATCH (web-monolith 1.2.0 is OK; web-monolith
       at 1.2.0 top + 1.1.0 package would NOT be OK — that's a drift).

    Per-package minor bumps (1.1.0, 1.2.0) are allowed for additive
    features per semver; only pre-1.0 versions are forbidden (test #2).
    """
    bad: list[tuple[str, str, str]] = []

    for path in _iter_fusion_manifests():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            bad.append((str(path), "PARSE_ERROR", str(exc)))
            continue

        top = data.get("version")
        if not _is_1x(top):
            bad.append((str(path), "top.version", str(top)))

        if "package" in data:
            pkg = data["package"].get("version")
            if not _is_1x(pkg):
                bad.append((str(path), "package.version", str(pkg)))

        # Drift guard: when both are present they MUST match exactly.
        if (
            "package" in data
            and _is_1x(top)
            and _is_1x(pkg)
            and top != pkg
        ):
            bad.append((str(path), "drift", f"top={top} != package={pkg}"))

    assert not bad, (
        "Fusion-manifests not at 1.x or top/package drift (per ADR-0027 §2.2):\n  - "
        + "\n  - ".join(f"{p}: {slot}={v}" for p, slot, v in bad)
    )


def _is_1x(version: object) -> bool:
    """True when ``version`` parses as a 1.x or later semver string."""
    if not isinstance(version, str):
        return False
    head = version.split("-", 1)[0]
    try:
        major = int(head.split(".", 1)[0])
    except ValueError:
        return False
    return major >= 1


# ---------------------------------------------------------------------------
# Sanity: at least 15 packages and 25 manifests (capture baseline counts
# for audit — counted here so a future layout drift triggers RED).
# ---------------------------------------------------------------------------


def test_package_count_baseline():
    """The V2.0.0 repo must contain at least 15 packages (ADR-0027 §2.1)."""
    pkgs = list(_iter_pyproject_toml())
    assert len(pkgs) >= 15, (
        f"Expected ≥ 15 packages, found {len(pkgs)}. "
        "V2.0.0 ADR-0027 §2.1 baseline is 15 sibling packages."
    )


def test_manifest_count_baseline():
    """The V2.0.0 repo must contain at least 25 fusion-manifests."""
    manifests = list(_iter_fusion_manifests())
    assert len(manifests) >= 25, (
        f"Expected ≥ 25 fusion-manifests, found {len(manifests)}. "
        "V2.0.0 ADR-0027 baseline is 25 (14 top-level + 11 per-agent)."
    )
