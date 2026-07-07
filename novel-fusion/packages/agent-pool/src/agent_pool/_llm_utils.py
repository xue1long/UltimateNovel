"""Shared LLM helpers used by all 14 agents' ``_run_with_llm`` paths.

Task 4.1 — every agent's LLM path needs two tiny utilities:

* :func:`extract_json` — strip markdown fences and find the outermost
  balanced JSON object/array in an LLM response.
* :func:`call_llm` — adapter-agnostic ``llm.chat(model_class, messages)``
  wrapper that tolerates both ``dict`` and ``ChatResponse`` return shapes.

Both are deliberately defensive: if anything goes wrong, raise
``json.JSONDecodeError`` / ``KeyError`` so the agent's
``run()`` dispatcher can fall back to the deterministic stub.
"""

from __future__ import annotations

import json
from typing import Any


def extract_json(text: str) -> str:
    """Return a JSON-parsable substring of ``text``.

    1. Try the whole text first (cheap path when LLM emits pure JSON).
    2. Try to find a markdown ``\\`\\`\\`json ... \\`\\`\\``` block.
    3. Scan for the first balanced ``{...}`` or ``[...]`` block.

    Raises ``json.JSONDecodeError`` if none of the strategies yield
    parseable JSON — the caller should treat this as a fallback signal.
    """
    if not isinstance(text, str):
        raise json.JSONDecodeError("non-string LLM response", str(text), 0)

    # 1. Whole text — best case.
    try:
        json.loads(text)
        return text
    except json.JSONDecodeError:
        pass

    # 2. Markdown fenced blocks — handle ```json / ``` without qualifier.
    for marker in ("```json", "```"):
        idx = text.find(marker)
        if idx < 0:
            continue
        start = idx + len(marker)
        end = text.find("```", start)
        if end < 0:
            break
        snippet = text[start:end].strip()
        try:
            json.loads(snippet)
            return snippet
        except json.JSONDecodeError:
            continue

    # 3. First balanced { ... } block.
    start = text.find("{")
    if start >= 0:
        depth = 0
        for end in range(start, len(text)):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    snippet = text[start : end + 1]
                    json.loads(snippet)  # validate
                    return snippet

    # 4. First balanced [ ... ] block — for array responses.
    start = text.find("[")
    if start >= 0:
        depth = 0
        for end in range(start, len(text)):
            if text[end] == "[":
                depth += 1
            elif text[end] == "]":
                depth -= 1
                if depth == 0:
                    snippet = text[start : end + 1]
                    json.loads(snippet)
                    return snippet

    raise json.JSONDecodeError("no JSON object/array found", text, 0)


def call_llm(llm: Any, model_class: str, messages: list[dict[str, Any]]) -> str:
    """Call ``llm.chat(model_class, messages)`` and return the text body.

    Adapters may return either a dict (``{"text": "..."}``) or a
    ``ChatResponse``-like object with a ``.text`` attribute.  Both
    shapes are accepted.

    Raises ``KeyError`` / ``AttributeError`` / ``RuntimeError`` for
    truly broken adapters — the agent dispatcher catches and falls
    back to the stub.
    """
    if llm is None:
        raise RuntimeError("llm is None")

    chat = getattr(llm, "chat", None)
    if not callable(chat):
        raise RuntimeError(f"llm adapter has no chat() method: {type(llm)!r}")

    result = chat(model_class, messages)

    # dict shape — used by web_monolith.adapters.llm_adapter.LLMAdapter
    if isinstance(result, dict):
        if "error" in result:
            raise RuntimeError(f"llm error: {result['error']}")
        if "text" not in result:
            raise KeyError("llm response missing 'text'")
        return str(result["text"])

    # Pydantic ChatResponse shape
    text = getattr(result, "text", None)
    if text is None:
        raise KeyError("llm response missing .text")
    return str(text)


__all__ = ["extract_json", "call_llm"]