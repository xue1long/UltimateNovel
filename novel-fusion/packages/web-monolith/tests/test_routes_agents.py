"""Tests for the /agents route family (Phase 4 W4).

W1 shipped 4 stub agents; W4 wires the route to the real ``agent_pool``
registry exposing 14 agents total (3 fusion-specific + 10 InkOS topology
+ 1 oh-story theme agent).
"""
from __future__ import annotations


def test_list_agents_returns_fourteen(app):
    """GET /agents lists all 14 registered L4 agents."""
    _app, client = app
    resp = client.get("/agents")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, list)
    names = {a["name"] for a in body}
    expected = {
        # Phase 2 fusion-specific
        "slop_judge", "canon_guard", "parallel_prose_critic",
        # Phase 4 W4 InkOS topology
        "radar", "planner", "composer", "architect", "writer",
        "observer", "reflector", "normalizer", "auditor", "reviser",
        # Phase 4 W4 oh-story-claudecode
        "theme_agent",
    }
    assert names == expected
    assert len(body) == 14


def test_invoke_agent_returns_task_id(app):
    """POST /agents/{name}/invoke returns 202 with a task_id and status."""
    _app, client = app
    resp = client.post(
        "/agents/slop_judge/invoke",
        json={
            "inputs": {"chapter_text": "hello world"},
            "metadata": {"chapter_id": "ch_001"},
        },
    )
    assert resp.status_code == 202
    body = resp.json()
    assert "task_id" in body
    assert body["status"] in {"pending", "clean", "running", "revise", "block"}


def test_invoke_unknown_agent_returns_404(app):
    """POST /agents/{unknown}/invoke returns 404."""
    _app, client = app
    resp = client.post(
        "/agents/no_such_agent/invoke",
        json={"inputs": {}, "metadata": {}},
    )
    assert resp.status_code == 404


def test_get_agent_result_returns_404_when_unknown(app):
    """GET /agents/{name}/result/{task_id} returns 404 for unknown task_id."""
    _app, client = app
    resp = client.get("/agents/slop_judge/result/does-not-exist")
    assert resp.status_code == 404


def test_invoke_radar_end_to_end(app):
    """POST /agents/radar/invoke + GET .../result/{task_id} round-trips a summary."""
    _app, client = app
    body_text = (
        "The harbour bell rang twice. Lin Huai mounted the steps of the "
        "stone tower, breath shallow. A second figure waited in the doorway."
    )
    resp = client.post(
        "/agents/radar/invoke",
        json={"inputs": {"body": body_text, "max_chars": 80}, "metadata": {}},
    )
    assert resp.status_code == 202
    payload = resp.json()
    assert "task_id" in payload
    assert payload["status"] in {"clean", "revise", "block"}
    assert payload["result"] is not None

    task_id = payload["task_id"]
    result_resp = client.get(f"/agents/radar/result/{task_id}")
    assert result_resp.status_code == 200
    cached = result_resp.json()
    assert cached["task_id"] == task_id
    assert "summary" in (cached["result"] or {})
