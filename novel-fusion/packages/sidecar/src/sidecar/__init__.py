"""novel-fusion-sidecar · Phase 3 bridge between parent orchestrator and 11-state workflow.

Layer 3.5 of the 8-layer novel-fusion architecture.
See ``docs/adr/0009-evolution-factory-mounting.md`` §3 (Phase 3 sidecar integration).

This package provides the **single dispatch façade** between the parent
orchestrator's task format (``tasks/evolve-*.json`` per
``shared/TASK-MESSAGE-SCHEMA.md``) and novel-fusion's
11-state workflow-engine (``workflow_pkg``).

Key surfaces:

* :class:`NovelFusionAdapter` — single entry point for the parent orchestrator.
* :class:`NovelFusionTask` — typed view over the 6 parent-bus modules.
* :class:`NovelFusionResult` — typed view over the workflow-engine output.
* :func:`map_nf_state_to_workflow_state` — explicit name mapping
  (``init/setting/outline/chapter_plan/draft/self_review/critic_review/
  revise/commit/memory_sync/finalize``  →  ``WorkflowState`` enum).
"""
__version__ = "1.0.0"

from .adapter import (
    NOVEL_FUSION_STATES,
    NOVEL_FUSION_TO_WORKFLOW,
    NovelFusionAdapter,
    NovelFusionResult,
    NovelFusionTask,
    map_nf_state_to_workflow_state,
)

__all__ = [
    "NovelFusionAdapter",
    "NovelFusionTask",
    "NovelFusionResult",
    "map_nf_state_to_workflow_state",
    "NOVEL_FUSION_STATES",
    "NOVEL_FUSION_TO_WORKFLOW",
    "__version__",
]