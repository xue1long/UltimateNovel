# novel-fusion · Documentation Index

> Phase 0 design complete. Phase 1+ implementation pending V1.2 decision-circle vote.

## Design Documents

| File | Purpose | Read Time |
|---|---|---|
| `novel-fusion-design.md` | Main design (22-project matrix + 8-layer architecture + 5-phase roadmap) | 15 min |
| `license-audit.md` | LICENSE audit of 22 source projects | 10 min |
| `fusion-manifest.schema.md` | JSON Schema for per-module contracts (Draft 2020-12) | 10 min |
| `ai-tic-unified-rule-table.md` | Unified anti-AI-tell rule table (59 rules) | 15 min |
| `diagrams/sequence-diagrams.md` | 5 Mermaid sequence diagrams | 10 min |
| `rules-json-patch/README.md` | rules.json patch for skill-evolution-studio integration | 3 min |

## Architecture Decision Records

| ADR | Title |
|---|---|
| `adr/0001-novel-fusion-architecture.md` | novel-fusion — 22 AI novel projects fusion architecture |
| `adr/0002-novel-fusion-phase1-implementation.md` | V1.3 Phase 1 implementation design (L1/L2/L3) |

## Competitive Analysis

| File | Purpose | Read Time |
|---|---|---|
| `competitive-analysis.md` | novel-fusion × UltimateNovel 8 层栈 vs 4 层架构对照;5 个真缺口 + 4 个伪缺口 | 10 min |
| `editor-modes.md` | L6 Editor 三种 backend 对照 (Markdown-only / Tiptap / DOCX+Word comments) | 8 min |

## L6 Editor Backend Options

L6 (Presentation / Editor) supports 3 interchangeable backends via `fusion-manifest.json public_api.protocol`:

| Backend | Inspiration | Target User | File Format |
|---|---|---|---|
| Markdown-only | neuro-book | Power users / git-friendly | Pure `.md` |
| Tiptap rich-text | Author + ai-novelist | Word-like UX authors | `.html` or `.md` |
| DOCX + Word comments | Author (killer feature) | Professional authors + editors | `.docx` |

See `editor-modes.md` for full spec, Phase 落地顺序, and manifest schema.

## Source projects (22)

See `license-audit.md` §1 for the full table.
