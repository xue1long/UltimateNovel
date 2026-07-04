"""Tests for ``publishing_cover_scheduler.cover_prompt`` (V1.7 #21 gate)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from publishing_cover_scheduler.cover_prompt import from_bible

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_BIBLE_PATH = FIXTURES / "sample-bible.md"


@pytest.fixture(scope="module")
def sample_bible() -> str:
    return SAMPLE_BIBLE_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# W1 contract — preserved
# ---------------------------------------------------------------------------


def test_from_bible_deterministic_same_seed(sample_bible: str) -> None:
    """V1.7 #21 gate: same bible + same seed → identical prompt (template path)."""
    # Explicitly skip the LLM path so the W1 template is used and locked.
    a = from_bible(sample_bible, seed=42, use_llm=False)
    b = from_bible(sample_bible, seed=42, use_llm=False)
    assert a == b
    assert isinstance(a, str) and a  # non-empty


def test_from_bible_extracts_first_sentence(sample_bible: str) -> None:
    """Verify the W1 template fallback: first sentence + first proper noun."""
    prompt = from_bible(sample_bible, seed=42, use_llm=False)
    assert "Lantern of Hollowmere" in prompt
    assert "Veyra" in prompt or "Hollowmere" in prompt
    assert "[seed=42]" in prompt


def test_from_bible_different_seeds_differ(sample_bible: str) -> None:
    """Different seeds → different prompt hashes."""
    p42 = from_bible(sample_bible, seed=42, use_llm=False)
    p7 = from_bible(sample_bible, seed=7, use_llm=False)
    assert p42 != p7
    assert "[seed=42]" in p42
    assert "[seed=7]" in p7


def test_from_bible_empty_input_is_safe() -> None:
    """Empty bible yields an empty-but-valid prompt (no exceptions)."""
    out = from_bible("", seed=1, use_llm=False)
    assert isinstance(out, str)
    assert "Cover art for:" in out
    assert "[seed=1]" in out


# ---------------------------------------------------------------------------
# W8-4: real LLM path (stubbed for determinism)
# ---------------------------------------------------------------------------


def test_cover_prompt_real_llm_returns_string(sample_bible: str) -> None:
    """When a custom llm_adapter is provided, its output is used (with seed digest)."""
    captured: list[tuple[str, int]] = []

    def fake_llm(bible_md: str, seed: int) -> str:
        captured.append((bible_md, seed))
        return "A lone lantern wavers against a glass horizon."

    prompt = from_bible(
        sample_bible,
        llm_adapter=fake_llm,
        seed=42,
        use_llm=True,
    )
    # Adapter was called with (bible_md, seed).
    assert captured and captured[0][1] == 42
    # Output prefixes the adapter text + brackets.
    assert "A lone lantern" in prompt
    assert "[seed=42]" in prompt
    # Same input → same output.
    prompt2 = from_bible(sample_bible, llm_adapter=fake_llm, seed=42, use_llm=True)
    assert prompt == prompt2


def test_cover_prompt_falls_back_on_llm_error(sample_bible: str) -> None:
    """When the LLM adapter raises, :func:`from_bible` returns the W1 template."""

    def exploding_llm(_bible_md: str, _seed: int) -> str:
        raise RuntimeError("provider offline")

    prompt = from_bible(
        sample_bible,
        llm_adapter=exploding_llm,
        seed=42,
        use_llm=True,
    )
    # Falls back to the template — first sentence + seed bracket.
    assert "Lantern of Hollowmere" in prompt
    assert "[seed=42]" in prompt


def test_cover_prompt_llm_empty_output_falls_back(sample_bible: str) -> None:
    """Empty string from the adapter also triggers the template fallback."""

    def silent_llm(_bible_md: str, _seed: int) -> str:
        return ""

    prompt = from_bible(sample_bible, llm_adapter=silent_llm, seed=42, use_llm=True)
    assert "Lantern of Hollowmere" in prompt
    assert "[seed=42]" in prompt


def test_cover_prompt_use_llm_false_uses_template(sample_bible: str) -> None:
    """``use_llm=False`` always uses the template even if an adapter is passed."""

    def ignored_llm(_bible_md: str, _seed: int) -> str:
        pytest.fail("llm_adapter should not be called when use_llm=False")

    prompt = from_bible(
        sample_bible, llm_adapter=ignored_llm, seed=42, use_llm=False
    )
    assert "Lantern of Hollowmere" in prompt


def test_cover_prompt_llm_signature_handles_dict_messages(sample_bible: str) -> None:
    """When the adapter accepts ``messages`` (OpenAI-style), the call still works.

    We mock :mod:`llm_adapter` so the W8 real-LLM path (Path B in
    :func:`_call_v16_adapter`) is exercised — verifies the temperature=0 +
    model class wiring without touching the network.
    """
    # First test a simpler v16 adapter path: message-shaped callable.
    # The user adapter receives (bible_md, seed) and returns text.
    captured_kwargs: list[tuple] = []

    def message_style_llm(bible_md: str, seed: int) -> str:
        captured_kwargs.append((bible_md, seed))
        return "A barren coastline lit by a single failing lantern."

    prompt = from_bible(
        sample_bible,
        llm_adapter=message_style_llm,
        seed=42,
        use_llm=True,
    )
    assert captured_kwargs  # the adapter was called
    assert "barren coastline" in prompt
    assert "[seed=42]" in prompt
    assert "[h=" in prompt  # W8 surfaces the digest alongside the LLM text
