"""Pydantic v2 request/response models for the web monolith.

These models back FastAPI's auto-generated OpenAPI schema and the
``response_model=`` validation on each route.  They are deliberately
separate from the underlying ``llm_adapter``/``memory_pkg`` data classes
so the HTTP boundary stays a pure transport-layer concern.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict

# -- shared config ----------------------------------------------------------

class _ApiModel(BaseModel):
    """All web-monolith API models use ``extra="forbid"`` so unknown
    fields surface as 422 ValidationError instead of being silently
    accepted at the HTTP boundary.
    """

    model_config = ConfigDict(extra="forbid")


# -- /projects --------------------------------------------------------------

class ProjectCreate(_ApiModel):
    """Body for ``POST /projects``."""

    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""


class ProjectRead(ProjectCreate):
    """Response for ``GET /projects`` and ``GET /projects/{id}``."""

    id: str
    created_at: str  # ISO 8601 UTC


# -- /chapters --------------------------------------------------------------

class ChapterCreate(_ApiModel):
    """Body for ``POST /chapters``."""

    project_id: str
    chapter_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=200)
    body_md: str = ""


class ChapterRead(ChapterCreate):
    """Response for ``GET /chapters`` and ``GET /chapters/{id}``."""

    state: str  # from workflow state machine
    word_count: int = 0
    created_at: str
    updated_at: str


class CommitRequest(_ApiModel):
    """Body for ``POST /chapters/{id}/commit``."""

    project_id: str
    chapter_id: str
    body_md: str
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    active_foreshadows: list[str] = Field(default_factory=list)


class CommitResponse(_ApiModel):
    """Response for the commit endpoint."""

    commit_id: str
    state: str
    persisted_to: list[str] = Field(default_factory=list)
    foreshadow_transitions: list[dict[str, str]] = Field(default_factory=list)


# -- /chapters/{id}/render -------------------------------------------------

class RenderRequest(_ApiModel):
    """Body for ``POST /chapters/{chapter_id}/render``."""

    project_id: str
    body_md: str = ""
    protocol: Literal["markdown-block", "tiptap", "docx"] = "markdown-block"


class RenderResponse(_ApiModel):
    """Response for ``POST /chapters/{chapter_id}/render``."""

    chapter_id: str
    html: str
    protocol: str
    used_fallback: bool = False


# -- /chapters/{id}/render-tiptap ------------------------------------------

class RenderTiptapRequest(_ApiModel):
    """Body for ``POST /chapters/{chapter_id}/render-tiptap``.

    Accepts a Tiptap JSON document (canonical rich-text format produced by
    the W3 frontend editor) and asks the backend to render it as HTML.
    """

    project_id: str
    tiptap_json: dict[str, Any] = Field(default_factory=dict)


# -- /agents ----------------------------------------------------------------

class AgentInvokeRequest(_ApiModel):
    """Body for ``POST /agents/{name}/invoke``."""

    inputs: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentInvokeResponse(_ApiModel):
    """Response for ``POST /agents/{name}/invoke`` and
    ``GET /agents/{name}/result/{task_id}``.
    """

    task_id: str
    status: Literal["pending", "running", "clean", "revise", "block"]
    result: dict[str, Any] | None = None
    error: str | None = None


# -- /quality ---------------------------------------------------------------

class QualityReviewRequest(_ApiModel):
    """Body for ``POST /quality/review``."""

    chapter_id: str
    body_md: str
    dimension_weights: dict[str, float] | None = None


class QualityReviewResponse(_ApiModel):
    """Response for ``POST /quality/review``."""

    chapter_id: str
    verdict: Literal["clean", "revise", "block"]
    per_dimension_scores: dict[str, float] = Field(default_factory=dict)
    ai_tic_violations: list[dict[str, Any]] = Field(default_factory=list)
    revisions_used: int = 0


class QualityApproveRequest(_ApiModel):
    """Body for ``POST /quality/approve`` (V2.1-J RBAC endpoint).

    ``verdict`` defaults to ``"approved"`` but the field exists so a
    future caller can record a manual ``"rejected"`` decision under
    the same audit trail.
    """

    project_id: str
    chapter_id: str
    verdict: Literal["approved", "rejected"] = "approved"


# -- /state -----------------------------------------------------------------

class ProjectState(_ApiModel):
    """Response for ``GET /state/{project_id}``."""

    project_id: str
    chapters: list[ChapterRead] = Field(default_factory=list)
    current_state: str = "draft"
    overdue_foreshadows: list[dict[str, str]] = Field(default_factory=list)
