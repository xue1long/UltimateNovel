"""Composer -- InkOS topology agent: plan -> scene-level prose draft.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Task 2.2 + 4.1 — agent supports both paths:

* ``_run_stub`` — original deterministic Plan → Scene dialogue rendering.
* ``_run_with_llm`` — ``inputs["llm"]`` is wired: ask the LLM for a
  ``ContextPackage`` "notes" addition that gets appended to
  ``chapter_trail``.  Any failure falls back to the stub.

Task 4.2 — additive ``orchestrated_context`` parameter:

* Both paths accept ``inputs["orchestrated_context"]`` as ``str | dict | None``.
* When provided as a ``str`` (Task 4.2 :class:`ContextOrchestrator.format_for_agent`
  output), it is appended to the system prompt under a labelled section so the
  LLM sees POV / info-boundary / hook state.
* When provided as a ``dict`` (legacy ContextPackage JSON), the original
  Task 4.1 behaviour is preserved verbatim — stub pulls the first beat
  into ``notes``.
* Backward-compatible — existing tests / callers unaffected.

Input:  ``{"llm"?: LLMAdapter, "intent": dict, "truth_files"?: dict,
        "base_context"?: dict, "orchestrated_context"?: str | dict}``
Output: ``AgentResult(output={"draft"?: str, "notes"?: str, ...})``
"""
from __future__ import annotations

import json
import time
from typing import Any

from pydantic import ValidationError

from ._llm_utils import call_llm, extract_json
from .base import Agent, AgentResult, register
from .prompts import COMPOSER_SYSTEM_PROMPT, composer_user_template

# System-prompt suffix appended when ``orchestrated_context`` arrives as
# ``str`` (Task 4.2 :class:`ContextOrchestrator` Markdown output).
# Same label convention as Writer for cross-agent consistency.
_CONTEXT_STR_SUFFIX_HEADER = "\n\n## 当前上下文（已编排）\n"


@register
class Composer(Agent):
    agent_id = "Composer"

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
    def _build_system_prompt(inputs: dict[str, Any]) -> str:
        """Build the LLM system prompt — Task 4.2 ``orchestrated_context: str`` injection.

        - When ``inputs["orchestrated_context"]`` is a non-empty ``str``,
          append it under a labelled section so the LLM can treat it as
          authoritative POV / info-boundary / hook state.
        - All other inputs / shapes are unaffected.
        """
        orchestrated = inputs.get("orchestrated_context")
        base = COMPOSER_SYSTEM_PROMPT
        if isinstance(orchestrated, str) and orchestrated.strip():
            return base + _CONTEXT_STR_SUFFIX_HEADER + orchestrated
        return base

    # -- with LLM -----------------------------------------------------------

    async def _run_with_llm(
        self, inputs: dict[str, Any], llm: Any,
    ) -> AgentResult:
        t_start = time.perf_counter()
        prompt = composer_user_template(inputs)
        # Task 4.2 — append orchestrated context (str form) to system prompt.
        system_prompt = self._build_system_prompt(inputs)
        text = call_llm(llm, "standard", [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ])
        data = json.loads(extract_json(text))
        notes = str(data.get("notes", "")).strip() if isinstance(data, dict) else ""
        elapsed = int((time.perf_counter() - t_start) * 1000)
        # Task 4.2 — surface context injection status.
        orchestrated = inputs.get("orchestrated_context")
        ctx_injected = bool(
            (isinstance(orchestrated, str) and orchestrated.strip())
            or isinstance(orchestrated, dict)
        )
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={"notes": notes, "backend": "llm"},
            elapsed_ms=elapsed,
            metadata={
                "backend": "llm",
                "model_class": "standard",
                "context_injected": ctx_injected,
            },
        )

    # -- stub (no LLM) ------------------------------------------------------

    async def _run_stub(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        # 兼容两种入参：旧的 ``plan`` / 新的 ``intent``
        plan: list[dict[str, Any]] = []
        if isinstance(inputs.get("plan"), list):
            plan = inputs["plan"]
        elif isinstance(inputs.get("intent"), dict):
            beats = inputs["intent"].get("beats") or []
            plan = [
                {
                    "scene": b.get("scene", f"scene_{i:02d}"),
                    "action": b.get("action", ""),
                    "character": b.get("character", ""),
                }
                for i, b in enumerate(beats)
                if isinstance(b, dict)
            ]
        voice: str = inputs.get("voice", "default")

        parts: list[str] = []
        for entry in plan:
            scene = str(entry.get("scene", "scene"))
            action = str(entry.get("action", "")).strip()
            character = str(entry.get("character", "")).strip()
            paragraph = (
                f"[{scene}] [{character or 'narrator'}/{voice}] "
                f"{action}"
            )
            parts.append(paragraph)

        draft = "\n\n".join(parts) if parts else ""

        # LLM 缺席时，仍允许添加一段「stub notes」到 chapter_trail
        notes = ""
        orchestrated = inputs.get("orchestrated_context") or inputs.get("base_context")
        if isinstance(orchestrated, dict):
            beats = (orchestrated.get("intent") or {}).get("beats") or []
            if beats:
                first_beat = beats[0] if isinstance(beats[0], dict) else {}
                notes = (
                    f"stub note: scene_00 焦点是 "
                    f"{first_beat.get('character', '?')}, "
                    f"目标字数约 {first_beat.get('est_words', 300)}."
                )

        elapsed = int((time.perf_counter() - t_start) * 1000)
        # Task 4.2 — surface whether the orchestrator's hand-off landed.
        # We treat either a non-empty ``str`` (Task 4.2 Markdown form) OR a
        # ``dict`` (Task 4.1 ContextPackage form) as a successful injection.
        orchestrated = inputs.get("orchestrated_context")
        ctx_injected = bool(
            (isinstance(orchestrated, str) and orchestrated.strip())
            or isinstance(orchestrated, dict)
        )
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "draft": draft,
                "scene_count": len(plan),
                "voice": voice,
                "notes": notes,
                "backend": "stub",
            },
            elapsed_ms=elapsed,
            metadata={
                "backend": "stub",
                "context_injected": ctx_injected,
            },
        )
