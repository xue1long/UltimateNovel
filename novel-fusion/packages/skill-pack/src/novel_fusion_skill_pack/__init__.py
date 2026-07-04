"""L7 Skill Pack — novel-fusion Phase 4 W6.

Provides the MCP server, Obsidian vault bridge, theme-agent hot-topic
analysis, and the 37-genre template catalogue from webnovel-writer.

For Phase 4 W6 the only public surface is :mod:`.mcp_server`.  Other
sub-modules are placeholders for W6 follow-ups.

NB: We intentionally **do not** eagerly import ``mcp_server`` here.
The MCP server's ``main()`` reads from stdin; under ``python -m
novel_fusion_skill_pack.mcp_server``, Python's runpy first imports
this package's ``__init__`` and *then* tries to execute the submodule
as ``__main__``.  An eager re-export causes runpy to skip the
re-execution ("found in sys.modules ... may result in unpredictable
behaviour") and ``main()`` never runs.  Callers should use the
console-script entry point ``novel-fusion-mcp`` instead, which works
regardless of the eager-import status.
"""
from __future__ import annotations

__version__ = "1.0.0"

__all__ = ["__version__"]