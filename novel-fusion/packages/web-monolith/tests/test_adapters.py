"""Tests for the L1/L2/L3/L5 adapter layer."""
from __future__ import annotations


def test_llm_adapter_module_importable():
    """``web_monolith.adapters.llm_adapter`` is importable."""
    from web_monolith.adapters import llm_adapter

    assert hasattr(llm_adapter, "LLMAdapter")
    assert hasattr(llm_adapter, "build_default_llm_adapter")


def test_memory_adapter_module_importable():
    """``web_monolith.adapters.memory`` is importable and exposes the factory."""
    from web_monolith.adapters import memory

    assert hasattr(memory, "MemoryAdapter")
    assert hasattr(memory, "build_default_memory_adapter")
    adapter = memory.build_default_memory_adapter()
    assert hasattr(adapter, "create_project")
    assert hasattr(adapter, "get_project")
    assert hasattr(adapter, "list_projects")
    assert hasattr(adapter, "upsert_chapter")
    assert hasattr(adapter, "get_chapter")
    assert hasattr(adapter, "list_chapters")
    assert hasattr(adapter, "get_state")


def test_workflow_adapter_module_importable():
    """``web_monolith.adapters.workflow`` exposes ``commit_chapter`` + states."""
    from web_monolith.adapters import workflow

    assert hasattr(workflow, "WorkflowAdapter")
    assert hasattr(workflow, "build_default_workflow_adapter")
    adapter = workflow.build_default_workflow_adapter()
    assert hasattr(adapter, "commit_chapter")
    assert hasattr(adapter, "list_states")
    states = adapter.list_states()
    assert isinstance(states, list)
    assert "committed" in states


def test_quality_gate_adapter_module_importable():
    """``web_monolith.adapters.quality_gate`` exposes review + verdict cache."""
    from web_monolith.adapters import quality_gate

    assert hasattr(quality_gate, "QualityGateAdapter")
    assert hasattr(quality_gate, "build_default_quality_adapter")
    adapter = quality_gate.build_default_quality_adapter()
    result = adapter.review("ch_001", "a chapter with words words words words")
    assert "verdict" in result
    assert "per_dimension_scores" in result
    # And the verdict should be cached.
    cached = adapter.get_verdict("ch_001")
    assert cached is not None
    assert cached["chapter_id"] == "ch_001"


def test_memory_adapter_end_to_end():
    """Create a project + chapter through the memory adapter, then read back."""
    from web_monolith.adapters import memory

    adapter = memory.build_default_memory_adapter()
    project = adapter.create_project("Story", "test")
    chapter = adapter.upsert_chapter(
        project["id"],
        {"chapter_id": "ch_1", "title": "T", "body_md": "hello world"},
    )
    assert chapter["chapter_id"] == "ch_1"
    fetched = adapter.get_chapter(project["id"], "ch_1")
    assert fetched is not None
    assert fetched["title"] == "T"

    state = adapter.get_state(project["id"])
    assert state["project_id"] == project["id"]
    assert any(c["chapter_id"] == "ch_1" for c in state["chapters"])


def test_workflow_adapter_commit_returns_response_shape():
    """``commit_chapter`` returns a CommitResponse-shaped dict."""
    from web_monolith.adapters import workflow

    adapter = workflow.build_default_workflow_adapter()
    result = adapter.commit_chapter(
        project_id="p1",
        chapter_id="c1",
        body_md="body",
        frontmatter={"k": "v"},
        active_foreshadows=[],
    )
    for key in ("commit_id", "state", "persisted_to", "foreshadow_transitions"):
        assert key in result
    assert result["state"] == "committed"
    assert isinstance(result["persisted_to"], list)
