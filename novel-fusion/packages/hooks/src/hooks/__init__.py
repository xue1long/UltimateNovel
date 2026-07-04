"""novel-fusion-hooks (Phase 3 W12).

Exposes a registry, default callbacks for the 4 events defined in
ADR-0003 §6.4 W12, and a ``fire(event, ctx)`` dispatcher.

    from hooks import HOOKS, register, fire

    @register("session-start")
    def cb(ctx): ...

    results = fire("session-start", {"project_root": "."})
"""

from .registry import (
    HOOKS,
    register,
    register_default,
    add_default_rehydrator,
    fire,
    reset,
    list_events,
    get_callbacks,
    reset_default_callbacks,
)

# Default-callback registration. Importing the event modules wires up
# the 4 default callbacks on the registry.
from . import session_start, pre_compact, pre_write, guard_outline

__all__ = [
    "HOOKS",
    "register",
    "register_default",
    "add_default_rehydrator",
    "fire",
    "reset",
    "list_events",
    "get_callbacks",
    "reset_default_callbacks",
    "session_start",
    "pre_compact",
    "pre_write",
    "guard_outline",
]
__version__ = "1.0.0"
