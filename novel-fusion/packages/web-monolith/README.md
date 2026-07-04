# novel-fusion-web-monolith

[![version](https://img.shields.io/badge/version-1.0.0-blue)]()

**Layer 7** of the 8-layer novel-fusion architecture. FastAPI backend skeleton (Phase 4 W1 + V1.7-V1.9 evolution) that exposes the L1 (llm-adapter) + L2 (memory) + L3 (workflow-engine) + L5 (quality-gate) layers behind a single REST surface: `/projects`, `/chapters`, `/state`, `/agents`, `/quality`, plus a `/healthz` probe + V1.7 WS progress fan-out + V1.9 `/metrics` Prometheus endpoint + V1.9 S3 + CloudFront signed update channel.

## Status

- **Phase**: V2.0.0 stable (per ADR-0027)
- **Module ID**: `web-monolith`
- **Version**: `1.0.0`
- **License**: MIT

## Quick start

```bash
cd novel-fusion
pip install -e packages/web-monolith
python -c "from web_monolith import create_app; print(create_app().title)"
PYTHONPATH=packages/web-monolith/src pytest packages/web-monolith/tests/ -v
```

## Tiptap UI (Phase 4 W3)

The W3 frontend swaps the W2 markdown `<textarea>` for a **Tiptap 2.x**
rich-text editor.  Components:

- `frontend/src/components/MarkdownEditor.vue` — Tiptap editor
- `frontend/src/views/ChapterEditView.vue` — single editor + toolbar + preview toggle
- `frontend/src/components/MarkdownPreview.vue` — read-only preview pane

### Editor configuration

- **Library**: `@tiptap/vue-3` + `@tiptap/starter-kit` (bold, italic,
  strike, code, headings 1-3, paragraphs, lists, blockquote, code block,
  horizontal rule, history).
- **Extensions**: `@tiptap/extension-link` (with `openOnClick: false` so
  editing the link via toolbar doesn't navigate), `@tiptap/extension-placeholder`
  with the prompt "Start writing your chapter...".
- **Toolbar**: 8 buttons — **B**, *I*, H1, H2, List, Link, Quote, `</>`.
- **Output format**: Tiptap JSON (the canonical rich-text representation),
  emitted via `editor.getJSON()` and forwarded to `update:modelValue`.

### Canonical content format

Chapters are now authored as Tiptap JSON, not raw markdown.  The backend
mirrors this — `POST /chapters/{id}/commit` continues to accept
`body_md` (the L3 workflow gate runs on the rendered markdown) but the
W3 frontend derives that string from the live Tiptap doc by walking all
`text` leaves.

The new backend endpoint:

- `POST /chapters/{id}/render-tiptap`
  - **Body**: `{"project_id": "...", "tiptap_json": {"type": "doc", "content": [...]}}`
  - **Response**: `{"chapter_id": "...", "html": "...", "protocol": "tiptap", "used_fallback": false}`

This is the canonical path for preview rendering.  When the optional
L6 `editor-tiptap` package is importable we validate the doc shape;
otherwise we render best-effort so the route never 500s.

### Preview mode

The W3 view uses a single Tiptap editor instance.  A toolbar **Preview**
button calls `editor.setEditable(false)` so the same `<EditorContent>`
becomes read-only; the `MarkdownPreview.vue` pane fetches the canonical
HTML via `POST /chapters/{id}/render-tiptap`.  No second editor is
created — toggle is just `editable` + visibility of the preview pane.

### Backend storage

The L2 memory store still persists `body_md` (markdown text derived
from the Tiptap doc) so existing routes and the L3 workflow gate remain
unchanged.  Future releases will store the canonical Tiptap JSON
alongside the markdown for round-trip editing.

## 14 L4 agents (Phase 2 + Phase 4 W4)

`GET /agents` lists the full set; `POST /agents/{slug}/invoke` runs an agent
and returns a `task_id` you can poll with `GET /agents/{slug}/result/{task_id}`.

### Phase 2 — fusion-specific (3)

| Slug | Class | Role |
|---|---|---|
| `slop_judge` | `SlopJudge` | Mechanical regex + LLM-judge for AI-tic prose slop (autonovel style) |
| `canon_guard` | `CanonGuard` | Per-paragraph story-bible consistency check (claude-novel-workflow style) |
| `parallel_prose_critic` | `ParallelProseCritic` | 3-perspective tribunal prose critique (novelist-sqlite MIT style) |

### Phase 4 W4 — InkOS 10-agent topology (10)

| Slug | Class | Role |
|---|---|---|
| `radar` | `Radar` | Ingest a chapter and return an ink summary + key sentences |
| `planner` | `Planner` | Convert outline beats (`##` headings) into a scene plan |
| `composer` | `Composer` | Render the plan as scene-level prose draft blocks |
| `architect` | `Architect` | Build `pacing.json` (word estimates) + cleaned `outline.md` |
| `writer` | `Writer` | Stitch plan + pacing into a final chapter body |
| `observer` | `Observer` | Detect n-gram loops and compute a repetition score |
| `reflector` | `Reflector` | Classify tone (dialogue ratio) and estimate voice drift |
| `normalizer` | `Normalizer` | Collapse whitespace, fix punctuation, strip trailing spaces |
| `auditor` | `Auditor` | Meta-review of word/paragraph/sentence counts + sanity concerns |
| `reviser` | `Reviser` | Append a "Revision notes" block from the feedback list |

All ten are AGPL-3.0-or-later references borrowed under **idea-only** reuse
per ADR-0003 §4.2 — zero InkOS code reuse, only the topology.

### Phase 4 W4 — webnovel hot-topic analysis (1)

| Slug | Class | Role |
|---|---|---|
| `theme_agent` | `ThemeAgent` | Webnovel hot-topic analysis (mock toplist per genre; real toplist Phase 4+) |

Reference: oh-story-claudecode (MIT). The methodology is borrowed under
**idea-only** reuse; the implementation is fresh.
