"""Phase 1 smoke test — the package imports cleanly and exports the API surface.

The original Phase 0 test asserted that ``import llm_adapter`` raised
``NotImplementedError``. That contract is no longer in force — the
package is now a working Phase 1 implementation. We replace the test
with a positive import-and-API-surface check.
"""
from __future__ import annotations


def test_phase1_import_succeeds():
    """The package imports without raising and exposes the public API."""
    import llm_adapter

    # Version is the V2.0.0 stable marker (post-semver bump).
    assert llm_adapter.__version__.startswith("1.")

    # Core types are reachable from the top-level import.
    assert hasattr(llm_adapter, "ChatRequest")
    assert hasattr(llm_adapter, "ChatResponse")
    assert hasattr(llm_adapter, "ChatError")
    assert hasattr(llm_adapter, "ModelClass")
    assert hasattr(llm_adapter, "PromptCache")
    assert hasattr(llm_adapter, "chat_with_fallback")
    assert hasattr(llm_adapter, "estimate_cost")
