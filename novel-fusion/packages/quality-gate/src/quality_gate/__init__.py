"""L5 Quality Gate for novel-fusion (Phase 1 heuristic stubs).

Layer 5 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md and fusion-manifest.schema.md.

8-dim chapter acceptance gate ported from novelforge-agent:
1. required_beats       — heuristic: substring match
2. narrative_progress    — heuristic: word count
3. character_progress    — heuristic: named entity count
4. foreshadow_progress   — heuristic: advanced thread count
5. bible_consistency     — heuristic: violation count penalty
6. prose_rhythm          — heuristic: sentence length stddev
7. ending_hook           — heuristic: curiosity word detection
8. repetition            — heuristic: paragraph count

Phase 4: replace heuristics on dims 1-5 with LLM-judge evaluation.

Public API:
    Evaluator       # 8-dim chapter evaluator
    GateResult      # Frozen result dataclass
"""

from .evaluator import Evaluator, GateResult

__version__ = "0.1.0"

__all__ = [
    "Evaluator",
    "GateResult",
]
