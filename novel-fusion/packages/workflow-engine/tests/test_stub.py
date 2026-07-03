"""Stub test — verifies the package raises NotImplementedError until Phase 1."""

import pytest


def test_phase0_framework_stub():
    """Phase 0 framework shell raises NotImplementedError on import."""
    with pytest.raises(NotImplementedError):
        import workflow_pkg  # noqa: F401