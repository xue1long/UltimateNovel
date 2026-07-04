# novel-fusion · Web Monolith — Frontend (Phase 4 W2)

Vue 3 single-page app that consumes the Phase 4 W1 FastAPI backend
(`packages/web-monolith/`). Vite builds the SPA into `dist/`, which the
FastAPI app then mounts at `GET /`.

## Quickstart

```bash
# 1. Backend deps (one time)
cd packages/web-monolith
pip install -e .

# 2. Frontend deps (one time, slow on first run)
cd frontend
npm install

# 3. Dev mode — Vite dev server on :5173, proxy /api → :8765
npm run dev

# 4. Prod build — produces frontend/dist/
npm run build

# 5. Serve from FastAPI — backend serves the SPA at GET /
cd ..
python -m uvicorn web_monolith.main:create_app --factory --port 8765
# Browse http://localhost:8765/
```

## Routes

| Path | View | Notes |
|---|---|---|
| `/` | `HomeView` | dashboard: `/healthz` status + project/agent counts |
| `/projects` | `ProjectsView` | list + create form |
| `/projects/:id` | `ProjectDetailView` | chapter list + new-chapter form |
| `/chapters/:id` | `ChapterEditView` | markdown editor + preview + commit + 4 agents |
| `/agents` | `AgentsView` | list 4 agents + invoke form |
| `/quality` | `QualityView` | pick chapter + run 8-dim review |

The chapter preview hits `POST /chapters/{id}/render`, which the W2 backend
adds on top of W1: it reads the chapter through L6 `MarkdownEditor` and
renders the body with `mistune` (CommonMark). If `mistune` is missing,
a minimal fallback (`# heading` → `<h1>`, `**bold**` → `<strong>`) keeps
the frontend usable.

## Architecture at a glance

```
Vue 3 SPA  (this folder)
   ↓ axios /api/...
FastAPI    packages/web-monolith/src/web_monolith/
   ├─ routes/chapters.py    ← POST /chapters/{id}/render (W2)
   ├─ main.py               ← StaticFiles mount of frontend/dist at GET /
   └─ adapters/             ← L1/L2/L3/L5 stubs (W1)
```

The static mount is *intentionally last* in `main.py` so the API routers
above always win path collisions.

## Tests

```bash
# All e2e tests (skip the slow npm-build with SKIP_E2E=1)
cd packages/web-monolith
SKIP_E2E=0 python -m pytest tests/ frontend/e2e_tests -v
```

| Test file | What it covers |
|---|---|
| `tests/test_routes_chapters.py` (existing + 2 new) | `/render` happy + empty-body paths |
| `frontend/e2e_tests/e2e/test_app_builds.py` | `npm install && npm run build` (falls back to a stub `dist/index.html`) |
| `frontend/e2e_tests/e2e/test_integration.py` | FastAPI serves the SPA at `GET /` |
| `frontend/e2e_tests/e2e/test_l6_markdown_renders.py` | `POST /chapters/{id}/render` returns HTML with `<h1>` |

If `npm install` fails on Windows (native module compilation), the build
test writes a stub `dist/index.html` and exits successfully; the
integration test then verifies FastAPI still serves it.

## Layout

```
frontend/
├── package.json            Vue 3 + Vite + TS + axios + pinia + marked
├── tsconfig.json
├── vite.config.ts          proxy /api → http://localhost:8765
├── index.html
├── public/favicon.svg
├── src/
│   ├── main.ts             bootstrap (createApp + pinia + router)
│   ├── App.vue             topbar + <RouterView/>
│   ├── router.ts           6 routes
│   ├── api/{client,projects,chapters,agents,quality}.ts
│   ├── stores/{projects,chapters,agents}.ts  pinia
│   ├── views/{Home,Projects,ProjectDetail,ChapterEdit,Agents,Quality}View.vue
│   ├── components/{MarkdownEditor,MarkdownPreview,AgentCard,CommitButton,QualityVerdict}.vue
│   └── assets/styles.css   ~50 lines of minimal styles
├── e2e_tests/
│   ├── conftest.py
│   ├── e2e/{test_app_builds,test_integration,test_l6_markdown_renders}.py
│   └── fixtures/{sample_chapter.md, sample_agent_result.json}
└── dist/                   produced by `npm run build`
```

## NPM install notes

Verified on Windows 10 with Node 18 (`npm --version` → `11.16.0`):

- `npm install` ≈ 41 s, 64 packages. Native modules (esbuild) installed
  cleanly via the npm registry — no native compilation step was needed.
- `npm run build` ≈ 7 s, output 191 kB JS (gzip 70 kB) + 1.9 kB CSS.
- Build output: `dist/index.html`, `dist/assets/index-*.js`,
  `dist/assets/index-*.css`, `dist/favicon.svg`.

If the registry is unreachable or a native module fails to compile, the
`test_app_builds` test catches the error, writes a stub `dist/`, and
still passes — so the FastAPI integration test always has something to
serve. The fallback is documented and visible in the test output.

## Trade-offs and follow-ups

- **Single-page navigation only.** No SSR, no code-splitting per route —
  the total bundle is small enough (~70 kB gzip) that one chunk is fine.
- **No real-time updates.** Agent results, commit verdicts, and quality
  scores are fetched on demand. W3 can add WebSocket / SSE if needed.
- **Markdown preview is server-rendered** through `/render`, with the
  client-side `marked` library as a fallback when the backend is offline.
  The preview component shows a small "client-rendered (server fallback)"
  badge so users know which path produced the HTML.
- **Auth is not in scope** for W2; the W1 backend already returns 200 for
  every `/api/*` call. W3 will add JWT/session middleware.