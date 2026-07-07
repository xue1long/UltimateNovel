"""Writer -- InkOS topology agent: draft -> final chapter body.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Task 4.1 — agent now supports an LLM path:

* ``_run_stub`` — original deterministic H2/voice composition (preserved).
* ``_run_with_llm`` — when ``inputs["llm"]`` is wired, ask the LLM for a
  full chapter body in Markdown.  The LLM is asked to emit plain prose
  (not JSON), so we wrap it with safe-fallback to the stub on any failure.

Task 4.2 — additive ``orchestrated_context`` parameter:

* Both paths accept ``inputs["orchestrated_context"]`` as ``str | None``.
* When provided, the Markdown block is appended to the system prompt
  under a labelled section so the LLM sees POV / info-boundary / hook state.
* The stub surfaces ``metadata['context_injected']`` for test rigs.
* Backward-compatible — existing tests / callers unaffected.

Input:  ``{"plan": list[dict], "pacing": list[dict], "voice": str = "default",
         "style_guide"?: str, "context"?: str,
         "orchestrated_context"?: str, "llm"?: LLMAdapter}``
Output: ``{"chapter_body": str, "scene_count": int, "voice": str}``
"""
from __future__ import annotations

import json
import time
from typing import Any

from pydantic import ValidationError

from ._llm_utils import call_llm
from .base import Agent, AgentResult, register
from .prompts import WRITER_SYSTEM_PROMPT, writer_user_template

# System-prompt suffix appended when ``orchestrated_context`` is provided.
# The orchestrator (Task 4.2) already emits Markdown sections labelled
# "## 章节目标 / ## 角色 / ## 信息边界 / ## 活跃伏笔 …"; this header
# keeps them visually grouped inside the LLM's system-prompt budget.
_CONTEXT_SUFFIX_HEADER = "\n\n## 当前上下文（已编排）\n"


@register
class Writer(Agent):
    agent_id = "Writer"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        llm = inputs.get("llm")
        if llm is None:
            return await self._run_stub(inputs)
        try:
            return await self._run_with_llm(inputs, llm)
        except (json.JSONDecodeError, KeyError, ValidationError):
            return await self._run_stub(inputs)
        except RuntimeError:
            return await self._run_stub(inputs)
        except Exception:  # pragma: no cover
            return await self._run_stub(inputs)

    # -- shared helpers -----------------------------------------------------

    @staticmethod
    def _build_system_prompt(
        inputs: dict[str, Any],
        *,
        style_guide: str,
        context: str,
    ) -> str:
        """Build the LLM system prompt — base + optional orchestrated context.

        Task 4.2: when ``inputs["orchestrated_context"]`` is a non-empty
        ``str``, append it under a labelled header so the LLM can treat it
        as authoritative POV / info-boundary / hook state.
        """
        base = WRITER_SYSTEM_PROMPT.format(
            style_guide=style_guide or "（无）",
            context=context or "（无）",
        )
        orchestrated = inputs.get("orchestrated_context")
        if isinstance(orchestrated, str) and orchestrated.strip():
            return base + _CONTEXT_SUFFIX_HEADER + orchestrated
        return base

    # -- with LLM -----------------------------------------------------------

    async def _run_with_llm(
        self, inputs: dict[str, Any], llm: Any,
    ) -> AgentResult:
        t_start = time.perf_counter()
        plan: list[dict[str, Any]] = inputs.get("plan", []) or []
        pacing: list[dict[str, Any]] = inputs.get("pacing", []) or []
        voice: str = inputs.get("voice", "default")
        style_guide = inputs.get("style_guide", "") or ""
        context = inputs.get("context", "") or ""
        orchestrated = inputs.get("orchestrated_context", "") or ""

        system_prompt = self._build_system_prompt(
            inputs, style_guide=style_guide, context=context,
        )
        user_prompt = writer_user_template(inputs)
        text = call_llm(llm, "standard", [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])

        # Strip code-fence wrapping if the LLM forgot the instruction.
        body = text.strip()
        if body.startswith("```"):
            nl = body.find("\n")
            if nl >= 0:
                body = body[nl + 1:]
            fence_end = body.rfind("```")
            if fence_end >= 0:
                body = body[:fence_end].rstrip()

        # Empty LLM body — fall back to stub.
        if not body:
            return await self._run_stub(inputs)

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "chapter_body": body,
                "scene_count": len(plan),
                "voice": voice,
            },
            elapsed_ms=elapsed,
            metadata={
                "backend": "llm",
                "model_class": "standard",
                "context_injected": bool(
                    isinstance(orchestrated, str) and orchestrated.strip()
                ),
            },
        )

    # -- stub (no LLM) ------------------------------------------------------

    async def _run_stub(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        plan: list[dict[str, Any]] = inputs.get("plan", []) or []
        pacing: list[dict[str, Any]] = inputs.get("pacing", []) or []
        voice: str = inputs.get("voice", "default")
        # Task 4.2 — stub honours the parameter (does not break output),
        # but surfaces it in metadata so test rigs / downstream callers
        # can verify the orchestrator's hand-off landed.
        orchestrated = inputs.get("orchestrated_context", "") or ""

        # Build a scene -> est_words map from pacing for hints.
        word_hints: dict[str, int] = {
            str(p.get("scene", "")): int(p.get("est_words", 0))
            for p in pacing
            if isinstance(p, dict)
        }

        blocks: list[str] = ["# Chapter", ""]
        for idx, entry in enumerate(plan):
            scene_id = str(entry.get("scene", f"scene_{idx:02d}"))
            action = str(entry.get("action", "")).strip()
            character = str(entry.get("character", "narrator"))
            hint = word_hints.get(scene_id, 0)
            hint_str = f" (~{hint} words)" if hint else ""
            blocks.append(
                f"## {scene_id}{hint_str}\n\n"
                f"*({character}, voice={voice})*\n\n"
                f"{action}"
            )

        chapter_body = "\n\n".join(blocks)
        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "chapter_body": chapter_body,
                "scene_count": len(plan),
                "voice": voice,
            },
            elapsed_ms=elapsed,
            metadata={
                "backend": "stub",
                "context_injected": bool(
                    isinstance(orchestrated, str) and orchestrated.strip()
                ),
            },
        )
