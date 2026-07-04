"""theme_agent -- webnovel hot-topic analysis (oh-story-claudecode absorption).

Reference: oh-story-claudecode ``theme_agent`` (MIT).  Per ADR-0003 §4.2
this module is ``idea-only`` reuse -- the methodology is borrowed, the
real toplist integration is deferred to Phase 4+.  Until then a small
mock toplist per genre is used.

Input:  ``{"genre": str, "mock_toplist": list[dict] | None}``
Output: ``{"themes": list[str], "hooks": list[str], "tropes": list[str]}``
"""
from __future__ import annotations

import time
from typing import Any

from .base import Agent, AgentResult, register

# Mock toplists per genre -- would be replaced by a live scraper in Phase 4+.
_MOCK_TOPLISTS: dict[str, list[dict[str, str]]] = {
    "urban": [
        {"title": "Reborn as the CEO's Secret Heir", "tropes": "rebirth, hidden_identity, business"},
        {"title": "The Landlord's Algorithm", "tropes": "system, slice_of_life, business"},
        {"title": "Live-stream Detective", "tropes": "mystery, live_stream, comedy"},
    ],
    "xianxia": [
        {"title": "Cultivation Chat Group", "tropes": "chat_group, comedy, cultivation"},
        {"title": "Dual Cultivation Manual", "tropes": "dual_cultivation, harem, face_slap"},
        {"title": "Returning From the Immortal Realm", "tropes": "rebirth, modern, cultivation"},
    ],
    "romance": [
        {"title": "Contract Marriage with the CEO", "tropes": "contract, sweet, misunderstanding"},
        {"title": "Reborn to Save the Male Lead", "tropes": "rebirth, redemption, time_travel"},
        {"title": "Pampered by the Cold CEO", "tropes": "sweet, cold_male_lead, doting"},
    ],
    "scifi": [
        {"title": "Galactic Blacksmith", "tropes": "crafting, system, mecha"},
        {"title": "Reborn in 2099", "tropes": "rebirth, technology, revenge"},
        {"title": "Starship Chef", "tropes": "slice_of_life, cooking, space"},
    ],
}


@register
class ThemeAgent(Agent):
    agent_id = "ThemeAgent"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        genre: str = (inputs.get("genre", "") or "").strip().lower()
        mock_toplist = inputs.get("mock_toplist")

        if mock_toplist is None:
            mock_toplist = _MOCK_TOPLISTS.get(genre, _MOCK_TOPLISTS["urban"])

        themes: list[str] = []
        hooks: list[str] = []
        tropes: list[str] = []
        for entry in mock_toplist:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title", "")).strip()
            trope_blob = str(entry.get("tropes", "")).strip()
            if title:
                themes.append(title)
                hooks.append(f"Hook for {title}")
            for trope in trope_blob.split(","):
                trope = trope.strip()
                if trope and trope not in tropes:
                    tropes.append(trope)

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "genre": genre,
                "themes": themes,
                "hooks": hooks,
                "tropes": tropes,
                "source_count": len(themes),
                "toplist_source": "mock",
            },
            elapsed_ms=elapsed,
            metadata={},
        )
