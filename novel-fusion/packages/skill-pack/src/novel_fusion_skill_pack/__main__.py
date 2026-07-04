"""``python -m novel_fusion_skill_pack`` shim.

Allows the package to be invoked as a module so both
``python -m novel_fusion_skill_pack serve`` and the console-script
``novel-fusion-mcp serve`` work the same way.
"""
from novel_fusion_skill_pack.mcp_server import main

raise SystemExit(main())