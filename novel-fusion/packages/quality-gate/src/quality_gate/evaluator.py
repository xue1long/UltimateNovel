"""L5 Quality Gate — 8-dim chapter acceptance evaluator.

Each dimension returns a float 0.0-1.0 (1.0 = perfect).
Dimensions:
1. required_beats: did the chapter hit all planned beats?
2. narrative_progress: did the story advance meaningfully?
3. character_progress: did at least one character change?
4. foreshadow_progress: did at least one planted thread advance?
5. bible_consistency: did the chapter violate any canon?
6. prose_rhythm: sentence/paragraph length variety
7. ending_hook: does the chapter end with curiosity?
8. repetition: cosine similarity between adjacent paragraphs
"""

import math
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class GateResult:
    ok: bool
    per_dim_score: dict[str, float]
    verdict: str                         # "clean" | "revise" | "block"
    min_pass_rate: float = 0.75          # fraction of dims that must pass
    revise_recommendations: list[str] = field(default_factory=list)


@dataclass
class Evaluator:
    # Phase 1 stubs: all return 0.85-1.0 via heuristics
    # Phase 4: integrate LLM-judge for dims 1-5

    def required_beats(self, chapter: str, planned_beats: list) -> float:
        if not planned_beats:
            return 1.0
        hits = sum(1 for beat in planned_beats if beat.lower() in chapter.lower())
        return hits / len(planned_beats)

    def narrative_progress(self, chapter: str) -> float:
        # Stub: longer chapters = more progress (Phase 4: LLM-judge)
        words = len(chapter.split())
        return min(words / 2000, 1.0) if words > 0 else 0.5

    def character_progress(self, chapter: str) -> float:
        # Stub: count named entity mentions (Phase 4: LLM-judge)
        entities = re.findall(r"[A-Z一-鿿][a-z一-鿿]{1,10}", chapter)
        return min(len(set(entities)) / 10, 1.0) if entities else 0.3

    def foreshadow_progress(self, active_foreshadows: list) -> float:
        if not active_foreshadows:
            return 1.0
        advanced = sum(1 for f in active_foreshadows if f.get("state") in ("building", "paid"))
        return advanced / len(active_foreshadows)

    def bible_consistency(self, violations: list) -> float:
        return 1.0 - min(len(violations) / 5, 1.0)

    def prose_rhythm(self, chapter: str) -> float:
        # Stub: sentence length stddev > 5 = good variety (Phase 4: real rhythm analysis)
        sentences = re.split(r"[。！？.!?\n]", chapter)
        lengths = [len(s) for s in sentences if s.strip()]
        if not lengths:
            return 0.5
        avg = sum(lengths) / len(lengths)
        var = sum((l - avg) ** 2 for l in lengths) / len(lengths)
        return min(math.sqrt(var) / 20, 1.0)

    def ending_hook(self, chapter: str) -> float:
        last_200 = chapter[-200:] if len(chapter) > 200 else chapter
        curiosity_words = re.findall(r"(but|however|突然|却|可是|没想到|竟然|疑问|secret|mystery|unknown)", last_200, re.IGNORECASE)
        return min(len(curiosity_words) / 3, 1.0)

    def repetition(self, chapter: str) -> float:
        # Stub: paragraph count heuristic (Phase 4: embedding cosine)
        paragraphs = [p for p in chapter.split("\n\n") if p.strip()]
        return min(len(paragraphs) / 15, 1.0)

    def evaluate(
        self,
        chapter_text: str,
        planned_beats: Optional[list] = None,
        active_foreshadows: Optional[list] = None,
        bible_violations: Optional[list] = None,
        min_pass_rate: float = 0.75,
    ) -> GateResult:
        scores = {
            "required_beats": self.required_beats(chapter_text, planned_beats or []),
            "narrative_progress": self.narrative_progress(chapter_text),
            "character_progress": self.character_progress(chapter_text),
            "foreshadow_progress": self.foreshadow_progress(active_foreshadows or []),
            "bible_consistency": self.bible_consistency(bible_violations or []),
            "prose_rhythm": self.prose_rhythm(chapter_text),
            "ending_hook": self.ending_hook(chapter_text),
            "repetition": self.repetition(chapter_text),
        }
        passed = sum(1 for s in scores.values() if s >= 0.7)
        pass_rate = passed / len(scores)
        if pass_rate >= min_pass_rate:
            verdict = "clean"
        elif pass_rate >= 0.5:
            verdict = "revise"
        else:
            verdict = "block"

        recommendations = []
        if scores["required_beats"] < 0.7:
            recommendations.append("missing planned beats")
        if scores["bible_consistency"] < 0.7:
            recommendations.append("bible consistency violations")

        return GateResult(
            ok=verdict == "clean",
            per_dim_score=scores,
            verdict=verdict,
            min_pass_rate=min_pass_rate,
            revise_recommendations=recommendations,
        )
