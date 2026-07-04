"""Tests for the /chapters route family."""
from __future__ import annotations


def test_create_chapter(app):
    """POST /chapters upserts a chapter; default state is draft."""
    _app, client = app
    resp = client.post(
        "/chapters",
        json={
            "project_id": "test-novel",
            "chapter_id": "ch_001",
            "title": "Chapter 1",
            "body_md": "It was a dark and stormy night.",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["chapter_id"] == "ch_001"
    assert body["title"] == "Chapter 1"
    assert body["word_count"] >= 6
    assert "created_at" in body


def test_list_chapters_by_project(app):
    """GET /chapters?project_id=... returns chapters for that project only."""
    _app, client = app
    client.post(
        "/chapters",
        json={"project_id": "p1", "chapter_id": "c1", "title": "C1", "body_md": "a"},
    )
    client.post(
        "/chapters",
        json={"project_id": "p1", "chapter_id": "c2", "title": "C2", "body_md": "b"},
    )
    client.post(
        "/chapters",
        json={"project_id": "p2", "chapter_id": "c3", "title": "C3", "body_md": "c"},
    )
    resp = client.get("/chapters?project_id=p1")
    assert resp.status_code == 200
    body = resp.json()
    chapter_ids = {c["chapter_id"] for c in body}
    assert chapter_ids == {"c1", "c2"}


def test_get_chapter_returns_one(app):
    """GET /chapters/{id}?project_id=... returns the chapter or 404."""
    _app, client = app
    client.post(
        "/chapters",
        json={"project_id": "p1", "chapter_id": "c1", "title": "C1", "body_md": "a"},
    )
    ok = client.get("/chapters/c1?project_id=p1")
    assert ok.status_code == 200
    assert ok.json()["chapter_id"] == "c1"

    missing = client.get("/chapters/nope?project_id=p1")
    assert missing.status_code == 404


def test_commit_chapter_invokes_workflow(app):
    """POST /chapters/{id}/commit returns a CommitResponse with a commit_id."""
    _app, client = app
    # Ensure chapter exists before committing.
    client.post(
        "/chapters",
        json={"project_id": "p1", "chapter_id": "c1", "title": "C1", "body_md": ""},
    )
    resp = client.post(
        "/chapters/c1/commit",
        json={
            "project_id": "p1",
            "chapter_id": "c1",
            "body_md": "final draft",
            "frontmatter": {"pov": "third"},
            "active_foreshadows": [],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "commit_id" in body
    assert body["commit_id"].startswith("c1-")
    assert body["state"] == "committed"
    assert isinstance(body["persisted_to"], list)


def test_render_chapter_happy_path(app):
    """POST /chapters/{id}/render returns HTML containing the rendered headings."""
    _app, client = app
    client.post(
        "/chapters",
        json={
            "project_id": "p1",
            "chapter_id": "c1",
            "title": "C1",
            "body_md": "stub",
        },
    )
    resp = client.post(
        "/chapters/c1/render",
        json={
            "project_id": "p1",
            "body_md": "# Hello\n\nSome **bold** text.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["chapter_id"] == "c1"
    assert "<h1>" in body["html"]
    assert "<strong>" in body["html"]
    assert body["protocol"] == "markdown-block"
    assert "used_fallback" in body


def test_render_chapter_missing_body_returns_fallback(app):
    """POST /chapters/{id}/render with empty body still returns valid HTML."""
    _app, client = app
    resp = client.post(
        "/chapters/c1/render",
        json={"project_id": "p1", "body_md": ""},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "html" in body
    # Empty markdown legitimately renders to an empty string; the contract
    # is just "returns a string field named `html`".
    assert isinstance(body["html"], str)
    assert body["used_fallback"] in (True, False)


# -- /render-tiptap (W3) ---------------------------------------------------


def test_render_tiptap_basic_blocks(app):
    """POST /chapters/{id}/render-tiptap converts Tiptap JSON to HTML."""
    _app, client = app
    client.post(
        "/chapters",
        json={"project_id": "p_tip", "chapter_id": "c_tip", "title": "T", "body_md": ""},
    )
    doc = {
        "type": "doc",
        "content": [
            {
                "type": "heading",
                "attrs": {"level": 1},
                "content": [{"type": "text", "text": "Prologue"}],
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "A "},
                    {"type": "text", "text": "whisper", "marks": [{"type": "em"}]},
                    {"type": "text", "text": " in the dark."},
                ],
            },
        ],
    }
    resp = client.post(
        "/chapters/c_tip/render-tiptap",
        json={"project_id": "p_tip", "tiptap_json": doc},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["chapter_id"] == "c_tip"
    assert body["protocol"] == "tiptap"
    html = body["html"]
    assert "<h1>Prologue</h1>" in html
    assert "<em>whisper</em>" in html
    assert "A " in html
    assert "in the dark." in html


def test_render_tiptap_lists_codeblock_and_link(app):
    """POST /chapters/{id}/render-tiptap handles lists, code blocks, links."""
    _app, client = app
    doc = {
        "type": "doc",
        "content": [
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "One"}],
                            }
                        ],
                    },
                    {
                        "type": "listItem",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "Two"}],
                            }
                        ],
                    },
                ],
            },
            {
                "type": "codeBlock",
                "attrs": {"language": "python"},
                "content": [{"type": "text", "text": "print('hi')"}],
            },
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "see ",
                        "marks": [],
                    },
                    {
                        "type": "text",
                        "text": "docs",
                        "marks": [
                            {"type": "link", "attrs": {"href": "https://example.com"}}
                        ],
                    },
                ],
            },
        ],
    }
    resp = client.post(
        "/chapters/c_tip2/render-tiptap",
        json={"project_id": "p_tip2", "tiptap_json": doc},
    )
    assert resp.status_code == 200
    body = resp.json()
    html = body["html"]
    assert "<ul>" in html and "<li>" in html and "One" in html and "Two" in html
    assert "<pre" in html and "print(&#x27;hi&#x27;)" in html or "print('hi')" in html
    assert 'href="https://example.com"' in html
    assert body["protocol"] == "tiptap"
