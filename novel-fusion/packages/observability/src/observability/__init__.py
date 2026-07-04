"""novel-fusion-observability (Phase 3 W11).

Exposes four submodules, one per NovelClaw artifact:

    progress         -> progress.log              (per state transition, L3)
    worker           -> worker.log                (per LLM call, L1)
    chapters_versions -> chapters/.versions/<id>/  (pre-revision snapshot, L2)
    status           -> status.json               (latest snapshot, L3)
"""

from . import progress, worker, chapters_versions, status

__all__ = ["progress", "worker", "chapters_versions", "status"]
__version__ = "1.0.0"
