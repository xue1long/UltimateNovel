"""L7 Skill Pack — MCP server (Phase 4 W6).

Exposes the novel-fusion web monolith's API surface over the
`Model Context Protocol`_ (JSON-RPC 2.0 over stdio).

The server wraps the same FastAPI app used by ``uvicorn
web_monolith.main:app`` and re-exports each route family as a
named MCP tool.  Clients (Claude Code, Cursor, Continue.dev, etc.)
connect to ``novel-fusion-mcp serve`` over stdio and discover the
tool catalogue via ``tools/list``.

Wire protocol (Phase 4 W6):

.. code-block:: json

    -> {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05",
                   "clientInfo": {"name": "claude-code", "version": "..."}}}
    <- {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion":
        "2024-11-05", "serverInfo": {"name": "novel-fusion-mcp",
                                    "version": "0.1.0a1"}}}

    -> {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    <- {"jsonrpc": "2.0", "id": 2, "result": {"tools": [...]}}

    -> {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "list_projects", "arguments": {}}}
    <- {"jsonrpc": "2.0", "id": 3, "result":
        {"content": [{"type": "json", "data": [...]}]}}

The transport is line-delimited JSON over stdin/stdout — no HTTP
framing, no websockets.  This keeps the server compatible with the
MCP stdio transport spec without pulling in FastMCP or httpx.

We deliberately do **not** import any LLM SDK — the server is a
pure JSON-RPC dispatcher.  The 5-sibling-package layout (LLM,
memory, workflow, agents, quality-gate) is reached *through* the
FastAPI app, not directly.

.. _Model Context Protocol: https://modelcontextprotocol.io/
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

_log = logging.getLogger("novel_fusion_skill_pack")

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "novel-fusion-mcp"
SERVER_VERSION = "0.1.0a1"


# ---------------------------------------------------------------------------
# Tool catalogue — mirrors the FastAPI route families.
# ---------------------------------------------------------------------------

TOOL_CATALOGUE: list[dict[str, Any]] = [
    {
        "name": "list_projects",
        "description": "Return all novel-fusion projects (Phase 4 W1).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "create_project",
        "description": "Create a new novel-fusion project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string", "default": ""},
            },
            "required": ["name"],
        },
    },
    {
        "name": "list_chapters",
        "description": "List chapters for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "commit_chapter",
        "description": "Run L3 commit gate and persist the chapter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "chapter_id": {"type": "string"},
                "body_md": {"type": "string"},
            },
            "required": ["project_id", "chapter_id", "body_md"],
        },
    },
    {
        "name": "list_agents",
        "description": "Return the 14 L4 agents (3 fusion + 10 InkOS + Theme).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "invoke_agent",
        "description": "Invoke an L4 agent and return its task_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "inputs": {"type": "object"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "review_chapter",
        "description": "Run L5 quality-gate review on a chapter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapter_id": {"type": "string"},
                "body_md": {"type": "string"},
            },
            "required": ["chapter_id", "body_md"],
        },
    },
    {
        "name": "subscribe_progress",
        "description": (
            "Subscribe to /ws/projects/{pid}/chapters/{cid}/progress. "
            "Returns the WS URL — the client opens the socket itself."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "chapter_id": {"type": "string"},
            },
            "required": ["project_id", "chapter_id"],
        },
    },
    # -----------------------------------------------------------------
    # V1.7 S3 W7 — Publishing pipeline (ADR-0023 §4)
    # -----------------------------------------------------------------
    {
        "name": "export_pdf",
        "description": (
            "Render every chapter of ``project_id`` to PDF via the "
            "publishing-latex pipeline.  Discovers the project root "
            "from the V1.6 web-monolith's /projects/{id} endpoint, "
            "then delegates to publishing_latex.pipeline.publish()."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "output_path": {"type": "string", "default": ""},
            },
            "required": ["project_id"],
        },
    },
    {
        "name": "export_epub",
        "description": (
            "Render every chapter of ``project_id`` to a single EPUB "
            "file via publishing_epub_tts.epub.build().  Project root "
            "is discovered the same way as export_pdf."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "output_path": {"type": "string"},
                "title": {"type": "string", "default": ""},
                "author": {"type": "string", "default": ""},
            },
            "required": ["project_id", "output_path"],
        },
    },
    {
        "name": "tts_chapter",
        "description": (
            "Render a single chapter to an MP3 file using either "
            "Microsoft Edge TTS (free, no key) or ElevenLabs "
            "(premium, xi-api-key required).  The ``backend`` "
            "argument selects the engine.  If ``chapter_id`` is "
            "given, the chapter is fetched from the monolith; if "
            "``text`` is given directly, it is rendered as-is."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "default": ""},
                "chapter_id": {"type": "string", "default": ""},
                "text": {"type": "string", "default": ""},
                "backend": {
                    "type": "string",
                    "enum": ["edge", "elevenlabs"],
                    "default": "edge",
                },
                "voice_or_voice_id": {"type": "string"},
                "output_path": {"type": "string"},
                "api_key": {"type": "string", "default": ""},
            },
            "required": ["voice_or_voice_id", "output_path"],
        },
    },
]


# ---------------------------------------------------------------------------
# Dispatcher — map tool name → in-process handler that calls the FastAPI app
# via its in-process TestClient (no socket round-trip).
# ---------------------------------------------------------------------------


class _AppNotInstalled(RuntimeError):
    """Raised when the novel-fusion-web-monolith package can't be imported."""


def _get_app() -> Any:
    try:
        from web_monolith.main import app as fastapi_app  # type: ignore[import-not-found]
        return fastapi_app
    except Exception as exc:  # pragma: no cover - defensive
        raise _AppNotInstalled(
            "novel-fusion-web-monolith is not installed; "
            "run `pip install -e packages/web-monolith` first."
        ) from exc


def _call(method: str, path: str, json_body: dict | None = None) -> dict[str, Any]:
    """Hit the FastAPI app in-process via TestClient (no socket needed)."""
    from fastapi.testclient import TestClient  # stdlib sibling dep

    app = _get_app()
    with TestClient(app) as client:
        if method == "GET":
            resp = client.get(path)
        elif method == "POST":
            resp = client.post(path, json=json_body or {})
        elif method == "PUT":
            resp = client.put(path, json=json_body or {})
        elif method == "DELETE":
            resp = client.delete(path)
        else:  # pragma: no cover - defensive
            return {"error": f"unsupported HTTP method: {method}"}
    if resp.status_code >= 400:
        return {"error": resp.text, "status": resp.status_code}
    try:
        return resp.json()
    except Exception:
        return {"text": resp.text}


def _dispatch_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Route a tools/call to the matching FastAPI endpoint."""
    if name == "list_projects":
        return _call("GET", "/projects")
    if name == "create_project":
        return _call("POST", "/projects",
                     {"name": arguments["name"],
                      "description": arguments.get("description", "")})
    if name == "list_chapters":
        return _call("GET", f"/projects/{arguments['project_id']}/chapters")
    if name == "commit_chapter":
        return _call("POST", f"/projects/{arguments['project_id']}/chapters/{arguments['chapter_id']}/commit",
                     {"body_md": arguments["body_md"]})
    if name == "list_agents":
        return _call("GET", "/agents")
    if name == "invoke_agent":
        return _call("POST", f"/agents/{arguments['name']}/invoke",
                     {"inputs": arguments.get("inputs", {}),
                      "metadata": {}})
    if name == "review_chapter":
        return _call("POST", "/quality/review",
                     {"chapter_id": arguments["chapter_id"],
                      "body_md": arguments["body_md"]})
    if name == "subscribe_progress":
        # We can't actually open the WS over stdio (MCP is line-oriented
        # JSON-RPC; mixing WS frames in would corrupt the framing).
        # Hand the client the URL so they can open it themselves.
        return {"url": f"/ws/projects/{arguments['project_id']}/chapters/{arguments['chapter_id']}/progress"}
    # -----------------------------------------------------------------
    # V1.7 S3 W7 — Publishing pipeline (ADR-0023 §4)
    # -----------------------------------------------------------------
    if name == "export_pdf":
        return _dispatch_export_pdf(arguments)
    if name == "export_epub":
        return _dispatch_export_epub(arguments)
    if name == "tts_chapter":
        return _dispatch_tts_chapter(arguments)
    return {"error": f"unknown tool: {name}"}


# ---------------------------------------------------------------------------
# Publishing-pipeline dispatch (V1.7 S3 W7)
# ---------------------------------------------------------------------------


def _resolve_project_root(project_id: str) -> Path:
    """Discover the on-disk project root for ``project_id``.

    Two layers are tried, in order:

    1. The persistent L2 adapter (ADR-0022 §6.1) — ``PROJECTS_ROOT`` is
       set from ``NOVEL_FUSION_PROJECTS_ROOT`` or defaults to
       ``~/.novel-fusion/projects``.  Each project is a sibling
       subdirectory.
    2. A per-project ``memory.db`` next to the L1 ``memory_pkg`` SQLite
       store (fallback for installations that don't use the persistent
       adapter).
    """
    # 1) Persistent adapter
    try:
        from web_monolith.adapters.memory_persistent import PROJECTS_ROOT  # type: ignore[import-not-found]
        candidate = Path(PROJECTS_ROOT) / project_id
        if candidate.is_dir():
            return candidate
    except Exception:
        pass

    # 2) Memory package store (best-effort)
    try:
        from memory_pkg.layout import ProjectLayout  # type: ignore[import-not-found]
        # ProjectLayout has no per-project root helper exposed — fall
        # back to the V1.6 default vector root and check there.
        candidate = Path.home() / ".novel-fusion" / "vectors" / project_id
        if candidate.is_dir():
            return candidate.parent
    except Exception:
        pass

    # 3) Last resort — return the default persistent root even if it
    # doesn't exist yet; the caller will surface a clean error.
    return (
        Path(os.environ.get("NOVEL_FUSION_PROJECTS_ROOT",
                            str(Path.home() / ".novel-fusion" / "projects")))
        / project_id
    )


def _collect_chapter_bodies(project_id: str) -> list[dict[str, Any]]:
    """Fetch every chapter for ``project_id`` via the FastAPI in-process
    TestClient, returning ``[{"id": ..., "title": ..., "body_md": ...}, ...]``.

    Uses the existing ``/projects/{id}/chapters`` endpoint so the W7
    publish tools honour the same auth + contract as the rest of the
    MCP surface.
    """
    raw = _call("GET", f"/projects/{project_id}/chapters")
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for ch in raw:
        if not isinstance(ch, dict):
            continue
        out.append({
            "id": ch.get("id") or ch.get("chapter_id", ""),
            "title": ch.get("title", ""),
            "body_md": ch.get("body_md", ""),
        })
    return out


def _dispatch_export_pdf(arguments: dict[str, Any]) -> dict[str, Any]:
    """``export_pdf`` — render every chapter of a project to PDF."""
    project_id = arguments.get("project_id", "")
    if not project_id:
        return {"error": "export_pdf requires project_id"}
    output_path = arguments.get("output_path") or ""

    project_root = _resolve_project_root(project_id)
    if not project_root.is_dir():
        return {
            "error": f"project_root not found for project_id={project_id!r}; "
                     f"looked in {project_root}",
            "project_id": project_id,
        }

    try:
        from publishing_latex.pipeline import publish  # type: ignore[import-not-found]
    except Exception as exc:
        return {
            "error": f"publishing_latex not available: {type(exc).__name__}: {exc}",
        }

    try:
        out_dir = publish(project_root, "pdf")
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "project_id": project_id,
            "project_root": str(project_root),
        }

    return {
        "project_id": project_id,
        "project_root": str(project_root),
        "output_dir": str(out_dir),
        "output_path": output_path or str(out_dir),
        "format": "pdf",
    }


def _dispatch_export_epub(arguments: dict[str, Any]) -> dict[str, Any]:
    """``export_epub`` — render every chapter of a project to one EPUB."""
    project_id = arguments.get("project_id", "")
    if not project_id:
        return {"error": "export_epub requires project_id"}
    output_path = arguments.get("output_path", "")
    if not output_path:
        return {"error": "export_epub requires output_path"}

    chapters = _collect_chapter_bodies(project_id)
    if not chapters:
        return {
            "error": f"no chapters found for project_id={project_id!r}",
            "project_id": project_id,
        }

    title = arguments.get("title") or chapters[0].get("title") or project_id
    author = arguments.get("author") or project_id

    try:
        from publishing_epub_tts.epub import build  # type: ignore[import-not-found]
    except Exception as exc:
        return {
            "error": f"publishing_epub_tts not available: {type(exc).__name__}: {exc}",
        }

    out = Path(output_path).resolve()
    try:
        result = build(
            [c["body_md"] for c in chapters],
            title=title,
            author=author,
            output=out,
        )
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "project_id": project_id,
        }

    return {
        "project_id": project_id,
        "title": title,
        "author": author,
        "chapter_count": len(chapters),
        "output_path": str(result),
    }


def _dispatch_tts_chapter(arguments: dict[str, Any]) -> dict[str, Any]:
    """``tts_chapter`` — render a single chapter to MP3 via Edge or ElevenLabs."""
    backend = arguments.get("backend", "edge")
    voice = arguments.get("voice_or_voice_id", "")
    output_path = arguments.get("output_path", "")
    if not voice:
        return {"error": "tts_chapter requires voice_or_voice_id"}
    if not output_path:
        return {"error": "tts_chapter requires output_path"}

    # Resolve the chapter text.  Either ``text`` is given directly, or
    # we fetch ``chapter_id`` from ``project_id`` via the monolith.
    text = arguments.get("text", "")
    if not text:
        project_id = arguments.get("project_id", "")
        chapter_id = arguments.get("chapter_id", "")
        if not project_id or not chapter_id:
            return {
                "error": "tts_chapter requires either text, or "
                         "project_id+chapter_id",
            }
        chapters = _collect_chapter_bodies(project_id)
        match = next(
            (c for c in chapters if c["id"] == chapter_id),
            None,
        )
        if match is None:
            return {
                "error": f"chapter {chapter_id!r} not found in project "
                         f"{project_id!r}",
            }
        text = match.get("body_md", "")
        if not text:
            return {
                "error": f"chapter {chapter_id!r} has no body_md to speak",
            }

    out = Path(output_path).resolve()

    if backend == "elevenlabs":
        api_key = arguments.get("api_key", "") or os.environ.get(
            "ELEVENLABS_API_KEY", ""
        )
        try:
            from publishing_epub_tts.tts_elevenlabs import synthesize  # type: ignore[import-not-found]
        except Exception as exc:
            return {
                "error": f"publishing_epub_tts not available: "
                         f"{type(exc).__name__}: {exc}",
            }
        try:
            result = synthesize(text, voice, api_key, out)
        except Exception as exc:
            return {
                "error": f"{type(exc).__name__}: {exc}",
                "backend": "elevenlabs",
            }
        return {
            "backend": "elevenlabs",
            "voice_id": voice,
            "output_path": str(result),
        }

    # Default: edge
    try:
        from publishing_epub_tts.tts_edge import synthesize  # type: ignore[import-not-found]
    except Exception as exc:
        return {
            "error": f"publishing_epub_tts not available: "
                     f"{type(exc).__name__}: {exc}",
        }
    try:
        result = synthesize(text, voice, out)
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "backend": "edge",
        }
    return {
        "backend": "edge",
        "voice": voice,
        "output_path": str(result),
    }


# ---------------------------------------------------------------------------
# JSON-RPC dispatcher — handles initialize / tools/list / tools/call / ping.
# ---------------------------------------------------------------------------


def _make_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _make_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _handle(req: dict[str, Any]) -> dict[str, Any] | None:
    """Return None for notifications (no ``id`` field)."""
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "initialize":
        return _make_result(req_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "capabilities": {"tools": {}},
        })

    if method == "notifications/initialized":
        # Client → server "ready" signal.  No response (no id).
        return None

    if method == "ping":
        return _make_result(req_id, {})

    if method == "tools/list":
        return _make_result(req_id, {"tools": TOOL_CATALOGUE})

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(name, str):
            return _make_error(req_id, -32602, "tools/call requires ``name``")
        try:
            result = _dispatch_tool(name, args)
        except _AppNotInstalled as exc:
            return _make_error(req_id, -32000, str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            return _make_error(req_id, -32603, f"{type(exc).__name__}: {exc}")
        return _make_result(req_id, {
            "content": [{"type": "json", "data": result}],
            "isError": "error" in result,
        })

    return _make_error(req_id, -32601, f"method not found: {method!r}")


# ---------------------------------------------------------------------------
# stdio transport — line-delimited JSON.
# ---------------------------------------------------------------------------


def _serve_stdio() -> int:
    """Read JSON-RPC requests from stdin, write responses to stdout."""
    _log.debug("novel-fusion-mcp starting (stdio transport)")
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(json.dumps(
                _make_error(None, -32700, f"parse error: {exc}")
            ) + "\n")
            sys.stdout.flush()
            continue
        if not isinstance(req, dict):
            sys.stdout.write(json.dumps(
                _make_error(None, -32600, "request must be a JSON object")
            ) + "\n")
            sys.stdout.flush()
            continue
        try:
            resp = _handle(req)
        except Exception as exc:  # pragma: no cover - defensive
            resp = _make_error(req.get("id"), -32603,
                               f"{type(exc).__name__}: {exc}")
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def main() -> int:
    """Console entry — ``novel-fusion-mcp serve``."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="novel-fusion-mcp",
        description="novel-fusion Model Context Protocol server (Phase 4 W6)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="start the stdio JSON-RPC MCP server")

    args = parser.parse_args()
    if args.command == "serve":
        return _serve_stdio()
    parser.error(f"unknown command: {args.command}")
    return 2  # pragma: no cover


__all__ = [
    "PROTOCOL_VERSION",
    "SERVER_NAME",
    "SERVER_VERSION",
    "TOOL_CATALOGUE",
    "main",
]


if __name__ == "__main__":
    # Allow ``python -m novel_fusion_skill_pack.mcp_server serve`` AND
    # ``python -m novel_fusion_skill_pack serve`` (via the package
    # shim below) — both should kick the dispatcher.
    raise SystemExit(main())