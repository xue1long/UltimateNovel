"""L2 five-tier memory store for novel-fusion (Phase 1 W2 implementation).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This package is the Phase 1 W2 implementation:
- 5 storage types: state / sqlite_ts / canon / vector / foreshadow
- 5-class asymmetric atomic write fan-out
- Project directory layout convention

Public API:
    JSONState               # Tier 1: JSON state with atomic write + backup
    SQLiteTimeSeries        # Tier 2: append-only event log
    MarkdownCanon           # Tier 3: Markdown + YAML frontmatter projection
    VectorStore             # Tier 4: Qdrant/Chroma abstraction (JSON fallback for W2)
    ForeshadowLedger        # Tier 5: planted -> building -> paid | dropped | overdue
    Thread, ThreadState     # Foreshadow data classes
    commit_chapter          # 5-class asymmetric atomic write fan-out (async)
    commit_chapter_sync     # Sync entry point
    CommitResult            # Result dataclass
    ProjectLayout           # Project directory layout
"""
from .atomic_write import CommitResult, commit_chapter, commit_chapter_sync
from .canon import MarkdownCanon
from .foreshadow import ForeshadowLedger, Thread, ThreadState
from .layout import ProjectLayout
from .sqlite_ts import SQLiteTimeSeries
from .state import JSONState
from .vector import VectorStore

__version__ = "1.0.0"  # V2.0.0 stable (per ADR-0027)

__all__ = [
    "JSONState",
    "SQLiteTimeSeries",
    "MarkdownCanon",
    "VectorStore",
    "ForeshadowLedger",
    "Thread",
    "ThreadState",
    "commit_chapter",
    "commit_chapter_sync",
    "CommitResult",
    "ProjectLayout",
]
