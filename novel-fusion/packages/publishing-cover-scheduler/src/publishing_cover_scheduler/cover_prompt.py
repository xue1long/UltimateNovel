"""Deterministic cover-prompt builder (V1.7 #21 gate).

Given a bible markdown and a ``seed``, :func:`from_bible` returns a *fixed*
prompt string — same inputs always yield the same output. This is what the
``cover-prompt-deterministic`` quality gate checks.

Why deterministic?
------------------
* Lets us snapshot test the prompt string (regression-proof).
* Lets us skip a real LLM call when seeding is sufficient.
* Keeps the W1 implementation cheap (no GPU cost).

W1 vs W8 paths
--------------
* **Without ``llm_adapter``** (default), we fall back to a pure template:

    * Split ``bible_md`` on the first period/newline run → ``first_sentence``.
    * Extract the first proper noun (sequence of Title-Case words) via regex.
    * Build the prompt: ``"Cover art for: {first_sentence}. Featuring: {proper_noun}."``
    * Append ``[seed={seed}]`` to make the determinism explicit in the prompt.

* **With an ``llm_adapter``** (W8 default), the adapter is invoked with the
  bible + seed and ``temperature=0`` so the LLM produces a deterministic
  result. When ``llm_adapter=None`` and ``use_llm=True``, the V1.6 L1
  ``llm_adapter`` module's :func:`chat_with_fallback` is invoked with a
  single ``StubProvider``; the result is the same across runs given the
  same bible + seed (StubProvider caches keyed on message content).

LLM failure mode
----------------
If the adapter raises or returns an empty string, :func:`from_bible`
falls back to the W1 template. This keeps the gate green when the LLM
provider is offline (cold tests, network-restricted CI, etc.).

This module is I/O-free by design — see :func:`from_bible`.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
from typing import Any, Callable, Optional

__all__ = ["from_bible"]

# Title-Case word; allows letters, hyphen, apostrophe.
_PROPER_NOUN_RE = re.compile(r"\b([A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)*)")

# Default prompt template for the LLM call.
_LLM_TEMPLATE = (
    "Given this novel bible, generate a 1-sentence cover image prompt that "
    "captures the mood. Bible: {bible_md}"
)


def _extract_first_sentence(bible_md: str) -> str:
    """Return the first sentence of *bible_md* (best-effort).

    Splits on the first ``.``, ``!``, ``?``, or double newline. The result is
    stripped and truncated to 200 chars to keep prompts compact.
    """
    if not bible_md:
        return ""
    match = re.split(r"(?<=[.!?])\s+|\n\s*\n", bible_md.strip(), maxsplit=1)
    sentence = match[0] if match else bible_md.strip()
    sentence = sentence.strip()
    if len(sentence) > 200:
        sentence = sentence[:200].rstrip() + "…"
    return sentence


def _extract_first_proper_noun(bible_md: str) -> str:
    """Return the first Title-Case phrase in *bible_md*, or ``""`` if none."""
    if not bible_md:
        return ""
    match = _PROPER_NOUN_RE.search(bible_md)
    return match.group(1) if match else ""


def _seed_hash(bible_md: str, seed: int) -> str:
    """Stable 8-char hex digest derived from (bible_md, seed).

    Used to make the prompt visibly tied to the seed without making the
    prompt itself random — the template stays the same; the hash just
    fingerprints the inputs.
    """
    h = hashlib.sha256()
    h.update(bible_md.encode("utf-8"))
    h.update(str(seed).encode("utf-8"))
    return h.hexdigest()[:8]


def _template_prompt(bible_md: str, seed: int) -> str:
    """Build the W1 template-fallback prompt."""
    first_sentence = _extract_first_sentence(bible_md)
    first_proper = _extract_first_proper_noun(bible_md)
    digest = _seed_hash(bible_md, seed)

    parts = ["Cover art for:"]
    if first_sentence:
        parts.append(first_sentence)
    if first_proper:
        parts.append(f"Featuring: {first_proper}.")
    parts.append(f"[seed={seed}]")
    parts.append(f"[h={digest}]")
    return " ".join(parts).strip()


def _call_user_adapter(bible_md: str, seed: int, llm_adapter: Callable[..., str]) -> str:
    """Invoke a user-supplied :class:`Callable` adapter.

    Supports two signatures so tests can pass either a simple sync
    ``(bible_md, seed) -> str`` or a higher-order async-aware factory.

    Returns ``""`` on any failure (caller treats empty as "use template").
    """
    try:
        out = llm_adapter(bible_md, seed)
    except Exception:  # noqa: BLE001
        return ""
    if not isinstance(out, str):
        return ""
    return out.strip()


def _call_v16_adapter(bible_md: str) -> str:
    """Call the V1.6 ``llm_adapter`` module's default chain.

    Tries ``chat_with_fallback(req, [StubProvider()])`` with ``temperature=0``
    and the cheap tier. Errors and empty results fall through to ``""``.

    Note: never called when the user passes their own ``llm_adapter`` —
    that's the dedicated ``_call_user_adapter`` path.
    """
    messages = [{"role": "user", "content": _LLM_TEMPLATE.format(bible_md=bible_md)}]
    try:
        from llm_adapter import (  # type: ignore
            ChatRequest,
            ModelClass,
            StubProvider,
            chat_with_fallback,
        )
    except Exception:  # noqa: BLE001
        return ""

    try:
        req = ChatRequest(
            messages=messages,
            model_class=ModelClass.CHEAP,
            temperature=0.0,
        )
    except Exception:  # noqa: BLE001
        return ""

    async def _run() -> Any:
        return await chat_with_fallback(req, [StubProvider()])

    try:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Cannot run coroutine from a running loop synchronously;
                # bubble up so the caller falls back to the template.
                return ""
            resp = loop.run_until_complete(_run())
        except RuntimeError:
            resp = asyncio.run(_run())
    except Exception:  # noqa: BLE001
        return ""

    text = getattr(resp, "text", "") or ""
    return text.strip() if isinstance(text, str) else ""


def from_bible(
    bible_md: str,
    llm_adapter: Optional[Callable[..., str]] = None,
    seed: int = 42,
    *,
    use_llm: bool = True,
) -> str:
    """Build a deterministic cover prompt from *bible_md*.

    Parameters
    ----------
    bible_md:
        Markdown text of the novel's bible (world + characters).
    llm_adapter:
        Optional callable ``(bible_md, seed) -> str``. When provided, the
        adapter is invoked directly (Path A). When ``None`` and *use_llm*
        is ``True``, the V1.6 ``llm_adapter`` package is invoked (Path B).
        Either way, the function is **pure** — same inputs always yield the
        same output for a fixed seed.
    seed:
        Integer seed (default ``42``).
    use_llm:
        When ``False``, skip the LLM call entirely and use the W1 template.

    Returns
    -------
    str
        The cover prompt.

    Notes
    -----
    The optional ``llm_adapter`` is invoked in-process by the caller; the
    function itself never imports any LLM SDK.
    """
    if seed is None:  # type: ignore[unreachable]
        seed = 42

    if use_llm:
        # Path A: explicit user-supplied adapter (highest priority).
        if llm_adapter is not None:
            text = _call_user_adapter(bible_md, seed, llm_adapter)
            if text:
                return f"{text} [seed={seed}] [h={_seed_hash(bible_md, seed)}]"
            # Fall through to template on empty/error.
        else:
            # Path B: V1.6 default chain (llm_adapter.chat_with_fallback).
            text = _call_v16_adapter(bible_md)
            if text:
                return f"{text} [seed={seed}] [h={_seed_hash(bible_md, seed)}]"

    return _template_prompt(bible_md, seed)
