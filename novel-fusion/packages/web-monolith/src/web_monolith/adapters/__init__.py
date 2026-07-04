"""L7 adapter layer — thin facades over L1/L2/L3/L5 packages.

Each adapter exposes a small, stable interface for the routes to depend on.
The actual implementation is either backed by the real novel-fusion
package (production) or by an in-memory stub (tests / dev / Phase 4 W1).
"""
from .llm_adapter import LLMAdapter, build_default_llm_adapter
from .memory import MemoryAdapter, build_default_memory_adapter
from .memory_persistent import (
    PersistentMemoryAdapter,
    build_default_memory_adapter as build_default_persistent_memory_adapter,
)
from .quality_gate import QualityGateAdapter, build_default_quality_adapter
from .workflow import WorkflowAdapter, build_default_workflow_adapter

__all__ = [
    "LLMAdapter",
    "MemoryAdapter",
    "WorkflowAdapter",
    "QualityGateAdapter",
    "PersistentMemoryAdapter",
    "build_default_llm_adapter",
    "build_default_memory_adapter",
    "build_default_persistent_memory_adapter",
    "build_default_workflow_adapter",
    "build_default_quality_adapter",
]
