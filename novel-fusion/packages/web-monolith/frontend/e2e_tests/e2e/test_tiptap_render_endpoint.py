"""E2E: ``POST /chapters/{id}/render-tiptap`` covers the rich-text surface
area the W3 frontend editor emits — headings, marks (bold/em/code/link),
lists, code blocks, horizontal rules — and the response HTML contains the
expected element scaffolding.

This test is a companion to ``test_tiptap_integration.py``: it focuses on
the endpoint contract (payload shape → HTML output) without touching the
Vue 3 bundle.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _post_render(client: TestClient, doc: dict, chapter_id: str = "c_rich") -> dict:
    client.post(
        "/chapters",
        json={
            "project_id": "p_rich",
            "chapter_id": chapter_id,
            "title": "Rich chapter",
            "body_md": "",
        },
    )
    resp = client.post(
        f"/chapters/{chapter_id}/render-tiptap",
        json={"project_id": "p_rich", "tiptap_json": doc},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_render_tiptap_heading_and_paragraphs() -> None:
    """Headings render to <h1>..<h3>; paragraphs render to <p>."""
    from web_monolith.main import create_app

    app = create_app()
    with TestClient(app) as client:
        doc = {
            "type": "doc",
            "content": [
                {
                    "type": "heading",
                    "attrs": {"level": 1},
                    "content": [{"type": "text", "text": "Title"}],
                },
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "First paragraph."}],
                },
                {
                    "type": "heading",
                    "attrs": {"level": 2},
                    "content": [{"type": "text", "text": "Sub"}],
                },
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "Second paragraph."}],
                },
            ],
        }
        body = _post_render(client, doc)

    html = body["html"]
    assert "<h1>Title</h1>" in html
    assert "<h2>Sub</h2>" in html
    assert "<p>First paragraph.</p>" in html
    assert "<p>Second paragraph.</p>" in html


def test_render_tiptap_marks_lists_hr_codeblock() -> None:
    """Inline marks, lists, code blocks, and horizontal rules all render."""
    from web_monolith.main import create_app

    app = create_app()
    with TestClient(app) as client:
        doc = {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "plain "},
                        {
                            "type": "text",
                            "text": "bold",
                            "marks": [{"type": "bold"}],
                        },
                        {"type": "text", "text": " "},
                        {
                            "type": "text",
                            "text": "italic",
                            "marks": [{"type": "italic"}],
                        },
                        {"type": "text", "text": " "},
                        {
                            "type": "text",
                            "text": "code",
                            "marks": [{"type": "code"}],
                        },
                        {"type": "text", "text": " "},
                        {
                            "type": "text",
                            "text": "link",
                            "marks": [
                                {
                                    "type": "link",
                                    "attrs": {"href": "https://example.com/x"},
                                }
                            ],
                        },
                    ],
                },
                {
                    "type": "bulletList",
                    "content": [
                        {
                            "type": "listItem",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [{"type": "text", "text": "alpha"}],
                                }
                            ],
                        },
                        {
                            "type": "listItem",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [{"type": "text", "text": "beta"}],
                                }
                            ],
                        },
                    ],
                },
                {
                    "type": "codeBlock",
                    "attrs": {"language": "py"},
                    "content": [{"type": "text", "text": "print(1)"}],
                },
                {"type": "horizontalRule"},
            ],
        }
        body = _post_render(client, doc, chapter_id="c_rich2")
    html = body["html"]
    assert "<strong>bold</strong>" in html
    assert "<em>italic</em>" in html
    assert "<code>code</code>" in html
    assert '<a href="https://example.com/x">link</a>' in html
    assert "<ul>" in html and "<li>" in html
    assert "alpha" in html and "beta" in html
    assert "<pre" in html and "<code>print(1)</code>" in html
    assert "<hr>" in html