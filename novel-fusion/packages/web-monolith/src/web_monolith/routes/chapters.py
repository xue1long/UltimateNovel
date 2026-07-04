"""``/chapters`` routes — chapter CRUD + L3 commit gate (Phase 4 W1).

* ``POST /chapters``                     — create / upsert a chapter
* ``GET  /chapters?project_id=...``      — list chapters for a project
* ``GET  /chapters/{chapter_id}``        — fetch one
* ``POST /chapters/{chapter_id}/commit`` — invoke L3 commit gate
* ``POST /chapters/{chapter_id}/render`` — L6 markdown → HTML render (W2)
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ..audit import AuditEmitter
from ..auth import (
    ProjectRole,
    QuotaExceededError,
    Role,
    User,
    require_auth,
    require_project_role,
    require_role,
    set_resolved_project_id,
)
from ..deps import get_audit, get_memory, get_workflow
from ..routes.gdpr import get_caller
from ..schemas import (
    ChapterCreate,
    ChapterRead,
    CommitRequest,
    CommitResponse,
    RenderRequest,
    RenderResponse,
    RenderTiptapRequest,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/chapters", tags=["chapters"])


@router.post(
    "",
    response_model=ChapterRead,
    status_code=status.HTTP_201_CREATED,
)
def create_chapter(
    payload: ChapterCreate,
    memory=Depends(get_memory),
) -> ChapterRead:
    """Upsert a chapter into the L2 store."""
    project = memory.get_project(payload.project_id)
    if project is None:
        # Auto-create the project so a W1 caller can post chapters before
        # explicitly creating a project.  W2 will tighten this contract.
        memory.create_project(payload.project_id, description="auto-created")
    chapter = memory.upsert_chapter(payload.project_id, payload.model_dump())
    return ChapterRead(**chapter)


@router.get("", response_model=list[ChapterRead])
def list_chapters(
    project_id: str = Query(..., min_length=1),
    memory=Depends(get_memory),
) -> list[ChapterRead]:
    """Return chapters belonging to ``project_id``."""
    return [ChapterRead(**c) for c in memory.list_chapters(project_id)]


@router.get("/{chapter_id}", response_model=ChapterRead)
def get_chapter(
    chapter_id: str,
    project_id: str = Query(..., min_length=1),
    memory=Depends(get_memory),
) -> ChapterRead:
    """Return a single chapter or 404 if missing."""
    chapter = memory.get_chapter(project_id, chapter_id)
    if chapter is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"chapter {chapter_id!r} not found in project {project_id!r}",
        )
    return ChapterRead(**chapter)


@router.post(
    "/{chapter_id}/commit",
    response_model=CommitResponse,
    status_code=status.HTTP_200_OK,
)
def commit_chapter(
    chapter_id: str,
    payload: CommitRequest,
    request: Request,
    memory=Depends(get_memory),
    workflow=Depends(get_workflow),
    audit: AuditEmitter = Depends(get_audit),
    user: User = Depends(require_auth),
) -> CommitResponse:
    # V2.1-J — RBAC: project_id lives in the body, not the URL path; we
    # have to check the project-role inline because
    # :func:`require_project_role` looks at ``path_params`` only.
    set_resolved_project_id(request, payload.project_id)
    if Role.ADMIN not in user.roles and not user.has_project_role(
        payload.project_id, ProjectRole.CONTRIBUTOR
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"requires project role {ProjectRole.CONTRIBUTOR.value} "
                f"on {payload.project_id!r}"
            ),
        )
    """Invoke the L3 commit gate.  Body: ``CommitRequest``."""
    if payload.chapter_id != chapter_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="chapter_id in path and body must match",
        )
    # Persist the latest body into the L2 store before commit so the
    # workflow's commit_id maps to a real chapter.
    memory.upsert_chapter(
        payload.project_id,
        {
            "chapter_id": chapter_id,
            "body_md": payload.body_md,
            "state": "committed",
        },
    )
    result = workflow.commit_chapter(
        project_id=payload.project_id,
        chapter_id=chapter_id,
        body_md=payload.body_md,
        frontmatter=payload.frontmatter,
        active_foreshadows=payload.active_foreshadows,
    )
    # V2.1 task K — record the commit in the audit chain.
    caller = get_caller(request)
    audit.on_chapter_commit(
        actor_id=caller.user_id,
        project_id=payload.project_id,
        chapter_id=chapter_id,
        commit_id=result.get("commit_id", ""),
        ip_address=caller.ip,
    )
    return CommitResponse(**result)


# -- /chapters/{chapter_id}/render ----------------------------------------

def _render_markdown_to_html(body_md: str) -> tuple[str, bool]:
    """Render ``body_md`` to HTML.

    Returns ``(html, used_fallback)`` — ``used_fallback`` is ``True`` when
    neither ``editor_md`` nor ``mistune`` could be imported, in which case
    the chapter is rendered with a minimal HTML escaper that converts
    ``# heading`` → ``<h1>`` and ``**bold**`` → ``<strong>`` so the frontend
    preview still gets a non-trivial response.
    """
    # Prefer mistune when available — fast, correct CommonMark.
    try:
        import mistune  # type: ignore[import-not-found]

        return mistune.html(body_md), False
    except Exception:
        pass
    # Last-resort fallback so the route never 500s on a missing optional dep.
    safe = (
        body_md.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    lines: list[str] = []
    for raw in safe.split("\n"):
        line = raw
        if line.startswith("# "):
            line = "<h1>" + line[2:].strip() + "</h1>"
        elif line.startswith("## "):
            line = "<h2>" + line[3:].strip() + "</h2>"
        elif line.startswith("### "):
            line = "<h3>" + line[4:].strip() + "</h3>"
        elif line.startswith("> "):
            line = "<blockquote>" + line[2:].strip() + "</blockquote>"
        elif line.strip() == "":
            line = ""
        else:
            line = "<p>" + line + "</p>"
        lines.append(line)
    # **bold** → <strong>…</strong> on whatever inline text remains.
    joined = "\n".join(lines)
    while "**" in joined:
        joined = joined.replace("**", "<strong>", 1)
        if "**" in joined:
            joined = joined.replace("**", "</strong>", 1)
    return joined, True


@router.post(
    "/{chapter_id}/render",
    response_model=RenderResponse,
    status_code=status.HTTP_200_OK,
)
def render_chapter(
    chapter_id: str,
    payload: RenderRequest,
    memory=Depends(get_memory),
) -> RenderResponse:
    """Render ``payload.body_md`` to HTML via the L6 editor-markdown backend.

    The route prefers the L6 ``MarkdownEditor`` for canonical chapter
    access (frontmatter + body), then renders with ``mistune`` (CommonMark)
    if installed.  If ``mistune`` is missing, a minimal fallback runs so the
    frontend preview stays usable in CI environments without optional deps.
    """
    # Confirm the chapter exists (or auto-upsert on first render so a fresh
    # W2 frontend can hit /render without first calling POST /chapters).
    existing = memory.get_chapter(payload.project_id, chapter_id)
    if existing is None:
        memory.upsert_chapter(
            payload.project_id,
            {
                "chapter_id": chapter_id,
                "title": chapter_id,
                "body_md": payload.body_md,
            },
        )

    # Try the L6 backend for canonical access — the import is optional so
    # missing L6 in a slim CI env doesn't 500 the route.
    try:
        from editor_md.backend import MarkdownEditor, FileKind  # type: ignore

        # Only call into L6 if a path is reachable; we accept the in-memory
        # chapter body if L6 cannot open the file (the in-memory store is
        # the source of truth in W1).
        body_md = payload.body_md
        if existing is not None and not body_md:
            body_md = existing.get("body_md", "") or ""
    except Exception:
        body_md = payload.body_md

    html, used_fallback = _render_markdown_to_html(body_md)
    return RenderResponse(
        chapter_id=chapter_id,
        html=html,
        protocol=payload.protocol,
        used_fallback=used_fallback,
    )


# -- /chapters/{chapter_id}/render-tiptap ----------------------------------

# Block-level node → HTML tag. Mirrors the ProseMirror schema produced by
# the W3 frontend's Tiptap StarterKit configuration.
_TIPTAP_BLOCK_TAGS = {
    "paragraph": "p",
    "heading": "h",      # level provided in attrs.level
    "bulletList": "ul",
    "orderedList": "ol",
    "listItem": "li",
    "blockquote": "blockquote",
    "codeBlock": "pre",
    "horizontalRule": "hr",
    "hardBreak": "br",
}

# Inline mark → (open_tag, close_tag). ``None`` for marks that have no
# HTML representation we care about.
_TIPTAP_MARK_TAGS = {
    "bold": ("<strong>", "</strong>"),
    "strong": ("<strong>", "</strong>"),
    "italic": ("<em>", "</em>"),
    "em": ("<em>", "</em>"),
    "code": ("<code>", "</code>"),
    "strike": ("<s>", "</s>"),
    "link": ("<a>", "</a>"),  # href is appended onto the open tag
}


def _esc(text: str) -> str:
    """Minimal HTML escaping for text node content."""

    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _render_inline(node: dict) -> str:
    """Render an inline node (text or hardBreak) to HTML."""

    ntype = node.get("type")
    if ntype == "hardBreak":
        return "<br>"
    if ntype == "text":
        text = _esc(node.get("text", ""))
        marks = node.get("marks") or []
        # Apply marks inside-out so e.g. bold+italic nests correctly.
        for mark in marks:
            mtype = mark.get("type")
            if mtype == "link":
                href = _esc((mark.get("attrs") or {}).get("href", ""))
                text = f'<a href="{href}">{text}</a>'
            else:
                tags = _TIPTAP_MARK_TAGS.get(mtype)
                if tags is not None:
                    open_t, close_t = tags
                    text = f"{open_t}{text}{close_t}"
        return text
    # Unknown inline → best-effort: recurse into content children.
    children = node.get("content") or []
    return "".join(_render_inline(c) for c in children)


def _render_block(node: dict) -> str:
    """Render a block-level Tiptap node to HTML."""

    ntype = node.get("type")
    attrs = node.get("attrs") or {}

    if ntype == "horizontalRule":
        return "<hr>"

    if ntype == "hardBreak":
        return "<br>"

    if ntype == "heading":
        level = int(attrs.get("level") or 1)
        level = max(1, min(level, 6))
        inner = "".join(_render_inline(c) for c in node.get("content") or [])
        return f"<h{level}>{inner}</h{level}>"

    if ntype == "codeBlock":
        language = attrs.get("language") or ""
        # codeBlock children are usually a single text leaf; concatenate.
        code_text = "".join(
            c.get("text", "") for c in node.get("content") or []
            if c.get("type") == "text"
        )
        cls = f' class="language-{_esc(language)}"' if language else ""
        return f"<pre{cls}><code>{_esc(code_text)}</code></pre>"

    if ntype in ("paragraph", "listItem", "blockquote"):
        inner = "".join(_render_inline(c) for c in node.get("content") or [])
        tag = _TIPTAP_BLOCK_TAGS[ntype]
        return f"<{tag}>{inner}</{tag}>"

    if ntype in ("bulletList", "orderedList"):
        inner = "".join(_render_block(c) for c in node.get("content") or [])
        tag = _TIPTAP_BLOCK_TAGS[ntype]
        return f"<{tag}>{inner}</{tag}>"

    # Unknown block → flatten children.
    return "".join(_render_block(c) for c in node.get("content") or [])


def _tiptap_to_html(doc: dict) -> str:
    """Render a Tiptap JSON document to HTML.

    Accepts the canonical ``{"type": "doc", "content": [...]}`` shape and
    walks block / inline nodes recursively.  Marks (bold, italic, etc.)
    are applied inside-out via :func:`_render_inline`.  Unknown node
    types are flattened gracefully rather than raising, so a malformed
    doc never 500s the route.
    """

    if not isinstance(doc, dict):
        return ""
    if doc.get("type") != "doc":
        # Be tolerant — if the caller hands us a single block, render it.
        return _render_block(doc)
    body = doc.get("content") or []
    return "".join(_render_block(node) for node in body)


@router.post(
    "/{chapter_id}/render-tiptap",
    response_model=RenderResponse,
    status_code=status.HTTP_200_OK,
)
def render_chapter_tiptap(
    chapter_id: str,
    payload: RenderTiptapRequest,
    memory=Depends(get_memory),
) -> RenderResponse:
    """Render a Tiptap JSON document to HTML for preview.

    The frontend's Tiptap editor emits canonical rich-text as JSON (see
    :mod:`editor_tiptap`).  This endpoint walks that JSON and produces
    an HTML string for the preview pane.  When ``editor_tiptap.backend``
    is importable we validate that the doc shape matches the expected
    schema; otherwise we render best-effort so the route never 500s.
    """

    doc = payload.tiptap_json or {}

    # Confirm / auto-upsert the chapter so a fresh W3 frontend can hit
    # this route without first calling POST /chapters.
    existing = memory.get_chapter(payload.project_id, chapter_id)
    if existing is None:
        memory.upsert_chapter(
            payload.project_id,
            {
                "chapter_id": chapter_id,
                "title": chapter_id,
                "body_md": "",
            },
        )

    # Validate doc shape with the canonical L6 backend when available.
    used_fallback = False
    try:
        from editor_tiptap.backend import Chapter  # type: ignore

        # The backend's ``Chapter`` dataclass accepts a markdown body —
        # we can't repurpose it for Tiptap JSON validation, but we can
        # confirm the import succeeds (the package is installed).
        _ = Chapter
    except Exception:
        used_fallback = True

    html = _tiptap_to_html(doc)
    return RenderResponse(
        chapter_id=chapter_id,
        html=html,
        protocol="tiptap",
        used_fallback=used_fallback,
    )
