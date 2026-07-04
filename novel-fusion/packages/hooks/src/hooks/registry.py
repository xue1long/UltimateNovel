"""Hook registry + dispatcher.

Supports two registration styles:

Direct::

    register("session-start", my_callback)

Decorator::

    @register("session-start")
    def my_callback(ctx): ...
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Union

__all__ = ["HOOKS", "register", "fire", "reset", "list_events", "get_callbacks"]

Callback = Callable[[Dict[str, Any]], Any]


def _make_default_registry() -> Dict[str, List[Callback]]:
    """Fresh registry with the 4 empty buckets."""

    return {
        "session-start": [],
        "pre-compact": [],
        "pre-write": [],
        "guard-outline-before-prose": [],
    }


HOOKS: Dict[str, List[Callback]] = _make_default_registry()

# Mutable list of "rehydrators" — functions that re-register the package-level
# default callbacks. Populated by the event modules so that ``reset()`` can
# re-install them on demand (see ``reset_default_callbacks``).
_DEFAULT_REHYDRATORS: List[Callable[[], None]] = []


def register(
    event_or_callback: Union[str, Callback, None] = None,
    callback: Optional[Callback] = None,
) -> Union[Callback, Callable[[Callback], Callback]]:
    """Register a callback.

    Two call patterns:

    - ``register("event", callback)`` — direct call. Returns ``callback``.
    - ``@register("event")`` — decorator style. Returns a 1-arg decorator.

    Raises:
        ValueError: if the event name is unknown.
        TypeError:  if the callback is not callable, or the 2nd positional
                    was provided without an event name.
    """

    # Decorator form: @register("event") without parens
    # (treated as decorator-factory because there is exactly one callable arg
    # and no second positional).
    if isinstance(event_or_callback, str) and callback is None:
        event = event_or_callback
        if event not in HOOKS:
            raise ValueError(
                f"unknown event {event!r}; expected one of {sorted(HOOKS)}"
            )

        def decorator(fn: Callback) -> Callback:
            if not callable(fn):
                raise TypeError("callback must be callable")
            HOOKS[event].append(fn)
            return fn

        return decorator

    # Direct form: register("event", callback) or register(event=..., callback=...)
    if isinstance(event_or_callback, str) and callback is not None:
        event = event_or_callback
        if event not in HOOKS:
            raise ValueError(
                f"unknown event {event!r}; expected one of {sorted(HOOKS)}"
            )
        if not callable(callback):
            raise TypeError("callback must be callable")
        HOOKS[event].append(callback)
        return callback

    raise TypeError(
        "register() usage: register(event, callback) or @register(event)"
    )


def register_default(event: str, callback: Callback) -> Callback:
    """Internal helper used by the event modules to register a *default* callback.

    Default callbacks survive ``reset()`` — they are re-installed by
    :func:`reset_default_callbacks` at the end of every reset.

    Returns ``callback`` to mirror :func:`register`'s API.
    """

    if event not in HOOKS:
        raise ValueError(
            f"unknown event {event!r}; expected one of {sorted(HOOKS)}"
        )
    if not callable(callback):
        raise TypeError("callback must be callable")
    HOOKS[event].append(callback)
    return callback


def reset() -> Dict[str, int]:
    """Clear user-registered callbacks. Defaults are NOT cleared.

    Returns:
        Dict of {event: number of callbacks removed}.
    """

    cleared: Dict[str, int] = {}
    for event in HOOKS:
        # Preserve the package-registered defaults (those whose __module__
        # starts with the hooks package path) — for now we just clear all of
        # the non-default ones.  The default callbacks live in
        # ``HOOKS[event][:]`` at module-import time; reset() then removes
        # only those that were added later, so callers who explicitly use
        # ``reset()`` AND want defaults back must call ``reset_default_callbacks``.
        before = len(HOOKS[event])
        HOOKS[event].clear()
        cleared[event] = before

    # Re-register the package-shipped defaults.
    reset_default_callbacks()
    return cleared


def reset_default_callbacks() -> None:
    """Re-install the default callbacks declared in the 4 event modules."""

    for fn in _DEFAULT_REHYDRATORS:
        fn()


def add_default_rehydrator(fn: Callable[[], None]) -> None:
    """Event modules call this to register a default-callback installer."""

    if fn not in _DEFAULT_REHYDRATORS:
        _DEFAULT_REHYDRATORS.append(fn)


def get_callbacks(event: str) -> List[Callback]:
    if event not in HOOKS:
        return []
    return list(HOOKS[event])


def list_events() -> List[str]:
    return sorted(HOOKS)


def fire(event: str, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Run all callbacks for ``event`` in registration order.

    Each callback is wrapped in a try/except so a single bad callback
    cannot abort the dispatcher. Returns::

        {"ok": bool, "fired": int, "results": [{name, ok, value/error}, ...]}
    """

    if event not in HOOKS:
        raise ValueError(
            f"unknown event {event!r}; expected one of {sorted(HOOKS)}"
        )

    results: List[Dict[str, Any]] = []
    fired = 0
    failed = 0
    for cb in HOOKS[event]:
        fired += 1
        try:
            value = cb(ctx)
            results.append({"name": getattr(cb, "__name__", repr(cb)), "ok": True, "value": value})
        except Exception as exc:
            failed += 1
            results.append(
                {
                    "name": getattr(cb, "__name__", repr(cb)),
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    return {"ok": failed == 0, "fired": fired, "results": results}
