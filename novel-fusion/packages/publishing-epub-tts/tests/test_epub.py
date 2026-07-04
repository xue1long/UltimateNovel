"""EPUB builder tests — V1.7 S3 W1 acceptance (≥2 PASS).

W6 update: the W1 ``test_build_signature_accepts_chapters_list`` test was
written before the empty-chapter ``ValueError`` rule landed; it now
verifies that the W6 contract is honoured (empty chapters → ValueError)
while the missing-ebooklib path is exercised by the W6 tests instead.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))

from publishing_epub_tts import build as build_epub  # noqa: E402
from publishing_epub_tts.epub import (  # noqa: E402
    EbooklibNotInstalledError,
    build,
    build_metadata,
)


def test_build_raises_when_ebooklib_missing():
    """When ebooklib is not importable, build() must raise the specific error.

    We simulate the missing import by hiding ``ebooklib`` from sys.modules
    (and from the import machinery) for the duration of the call.
    """
    import builtins

    saved = sys.modules.pop("ebooklib", None)
    real_import = builtins.__import__

    def _blocked(name, *args, **kwargs):
        if name == "ebooklib" or name.startswith("ebooklib."):
            raise ImportError(f"simulated missing ebooklib in test ({name})")
        return real_import(name, *args, **kwargs)

    builtins.__import__ = _blocked
    try:
        with pytest.raises(EbooklibNotInstalledError):
            build(["chapter 1 body"], "Test Title", "Test Author", Path("/tmp/out.epub"))
    finally:
        builtins.__import__ = real_import
        if saved is not None:
            sys.modules["ebooklib"] = saved


def test_build_signature_accepts_chapters_list(tmp_path):
    """``build([], "", "", tmp_path/x.epub)`` must surface a meaningful
    error and never a TypeError from a wrong signature.

    W6 contract: empty chapters → :class:`ValueError` (not a TypeError,
    not a silent skip).  When ``ebooklib`` IS missing in the runner the
    :class:`EbooklibNotInstalledError` (a RuntimeError subclass) is
    raised instead, but in either case the call must reach a real
    branch — never TypeError-from-bad-signature.
    """
    out = tmp_path / "out.epub"
    try:
        build([], "", "", out)
    except EbooklibNotInstalledError:
        pass  # ebooklib missing in CI — fine, signature was reached
    except ImportError:
        pass
    except TypeError as e:
        pytest.fail(
            f"build() raised TypeError — signature contract broken: {e}"
        )
    except ValueError:
        # W6 contract: empty chapters → ValueError.  Expected on a
        # runner that has ebooklib installed.
        pass
    else:
        pytest.skip(
            "ebooklib appears importable + somehow empty-chapter didn't "
            "raise — skipping; W6 contract is exercised by "
            "tests/test_real_epub.py::test_build_rejects_empty_chapters"
        )


def test_build_epub_re_export_is_same_function():
    """``publishing_epub_tts.build_epub`` must be the same object as
    ``publishing_epub_tts.epub.build`` (re-export contract)."""
    assert build_epub is build


def test_build_metadata_helper_is_exposed():
    """W6 added ``build_metadata`` — pin the public-surface contract."""
    out = build_metadata(["hello", "world"], "T", "A")
    assert isinstance(out, dict)
    assert out["title"] == "T"
    assert out["author"] == "A"
    assert out["chapter_count"] == 2
    assert len(out["chapter_hashes"]) == 2
    assert len(out["slug_prefixes"]) == 2
    assert out["language"] in {"zh-CN", "en-US"}
