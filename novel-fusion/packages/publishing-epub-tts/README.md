# novel-fusion-publishing-epub-tts

> **L8 Publishing** — EPUB builder (ebooklib) + Edge TTS + ElevenLabs TTS.
> Phase 5 (V1.7) Sub-Sprint S3, Week 6 + Week 7.  Full real implementation.

## What's in W6-W7

- `epub.build(chapters, title, author, output)` — real ebooklib write (EpubBook + spine + TOC + markdown rendering).
- `epub.build_metadata(chapters, title, author)` — JSON-serialisable sidecar for the auditor.
- `tts_edge.synthesize(text, voice, output)` — real `edge_tts.Communicate.save()` plus chapter-hash MP3 cache (`~/.novel-fusion/mp3_cache/{md5}.mp3`).
- `tts_edge.synthesize_batch(texts, voice, output_dir)` — whole-novel bulk helper that reuses the cache.
- `tts_edge.VOICE_CATALOGUE` — 5 default Edge voices (zh / en / ja).
- `tts_edge.main` — console entry `novel-fusion-tts --text ... --voice ... --output ...`.
- `tts_elevenlabs.synthesize(text, voice_id, api_key, output)` — real `httpx.Client.stream` POST to `https://api.elevenlabs.io/v1/text-to-speech/{voice_id}` with `xi-api-key` header; chunked audio write to disk.
- `tts_elevenlabs.list_voices(api_key)` — `GET /v1/voices` returns the user's voice list.
- `MissingApiKeyError(ValueError)` — empty/whitespace key raises this (V1.7 #20 gate).  Subclass of `ValueError`, NOT generic `Exception`.

## MCP tools (W7 — wired into the V1.6 skill-pack MCP server)

Three new tools appear in `tools/list` alongside the 8 W6 entries:

| Tool | Dispatch |
|---|---|
| `export_pdf(project_id, output_path)` | `_resolve_project_root()` → `publishing_latex.pipeline.publish(root, "pdf")` |
| `export_epub(project_id, output_path, title?, author?)` | `GET /projects/{id}/chapters` → `publishing_epub_tts.epub.build(...)` |
| `tts_chapter(..., backend="edge"\|"elevenlabs", voice_or_voice_id, output_path, api_key?)` | Edge: `tts_edge.synthesize`; ElevenLabs: `tts_elevenlabs.synthesize` (falls back to `ELEVENLABS_API_KEY` env var when `api_key` is empty) |

Project-root discovery for the publishing tools uses two layered lookups:

1. `web_monolith.adapters.memory_persistent.PROJECTS_ROOT` (env-overridable via `NOVEL_FUSION_PROJECTS_ROOT`) — the canonical per-project directory.
2. `memory_pkg` vector root (`~/.novel-fusion/vectors/{id}`) — fallback for installations that don't run the persistent adapter.

## Install

W6+ flips `ebooklib`, `edge-tts`, and `markdown` to hard dependencies.  A single `pip install` is now enough:

```bash
pip install -e packages/publishing-epub-tts
# → installs pydantic + httpx + ebooklib + lxml + edge-tts + markdown
```

## CLI

```bash
novel-fusion-tts --text "你好，世界" --voice zh-CN-XiaoxiaoNeural --output hi.mp3
```

## Edge vs ElevenLabs — when to use which

| Use case | Backend | Why |
|---|---|---|
| Free preview / CI smoke tests / CI rendering | **Edge** (`tts_edge`) | No API key, ~50ms start latency, broad voice set |
| High-fidelity audiobook release / paid chapters | **ElevenLabs** (`tts_elevenlabs`) | Studio-grade neural voices, voice cloning, prosody control |
| zh-CN / zh-HK webnovel pipeline | **Edge** | Native Mandarin voices (Xiaoxiao / Yunxi / Yunyang / Xiaoyi) are mature |
| en-US long-form audiobook | **ElevenLabs** | Voice stability slider + emotion style |

The MCP tool `tts_chapter` accepts a `backend: "edge" | "elevenlabs"`
parameter and dispatches to the right `synthesize()` function.

## Cache behavior (W6)

`tts_edge.synthesize` writes an MD5 cache so identical chapters never
re-fetch:

- Cache key: `md5(voice + "\x00" + text)` (voice is mixed in to prevent
  cross-voice collisions).
- Cache location: `~/.novel-fusion/mp3_cache/{md5}.mp3`.  Override via
  the `NOVEL_FUSION_CACHE_DIR` env var, or pass `cache_dir=` per call
  (handy for hermetic tests).
- Second call for the same `(voice, text)` is a disk read — no Edge
  WebSocket round-trip.  `synthesize_batch` reuses the same cache
  across the whole novel, so a 50-chapter manuscript that shares
  even one repeated preface pays the network cost exactly once.

This is the W7 rate-limit mitigation called out in
`fusion-manifest.json::risk::R-EDGE-002`.

## Errors

| Error | Parent | When |
|---|---|---|
| `EbooklibNotInstalledError` | `RuntimeError` | `ebooklib`/`lxml` missing — install the package (now hard dep) |
| `EdgeTtsNotInstalledError` | `RuntimeError` | `edge-tts` missing — install the package (now hard dep) |
| `ValueError` | `ValueError` | empty chapters / empty title / empty author / empty text / empty voice |
| `MissingApiKeyError` | **`ValueError`** | ElevenLabs key empty/whitespace — V1.7 #20 gate |
| `httpx.HTTPStatusError` | `httpx.HTTPStatusError` | ElevenLabs non-2xx (401/429/etc.) |

`MissingApiKeyError` is intentionally a `ValueError` (NOT generic
`Exception`) so callers can `except ValueError` to catch both bad args
and missing config.

## Testing

```bash
cd packages/publishing-epub-tts
pytest -q
```

Expected: **31 passed, 1 skipped** on a workstation that has
`pip install ebooklib lxml markdown edge-tts` (the 1 skip is the
`test_real_epub` module guard when `ebooklib` is missing).  On a
clean checkout without `ebooklib`, you'll see ~23 passed + 1 skip
(the W6 EPUB tests skip together because of the importorskip guard).

All HTTP calls in `tts_elevenlabs` go through `httpx`, so they're
mockable via `httpx.MockTransport`.  No real network calls happen in
the test suite.  `tts_edge` tests monkey-patch
`edge_tts.Communicate` with a recording fake so no WebSocket traffic
hits the network.

## MCP 3 tools — example usage

```bash
# 1. Render a whole project to PDF
echo '{"jsonrpc":"2.0","id":1,"method":"tools/call",
      "params":{"name":"export_pdf",
                "arguments":{"project_id":"proj-7",
                             "output_path":""}}}' \
  | novel-fusion-mcp serve
# → {"output_dir": "/.../出版/pdf", "format": "pdf", ...}

# 2. Render a whole project to a single EPUB
echo '{"jsonrpc":"2.0","id":2,"method":"tools/call",
      "params":{"name":"export_epub",
                "arguments":{"project_id":"proj-7",
                             "output_path":"/tmp/novel.epub",
                             "title":"Riverstone",
                             "author":"Wen Yufan"}}}' \
  | novel-fusion-mcp serve

# 3. Synthesise a single chapter with Edge TTS
echo '{"jsonrpc":"2.0","id":3,"method":"tools/call",
      "params":{"name":"tts_chapter",
                "arguments":{"project_id":"proj-7",
                             "chapter_id":"ch_001",
                             "backend":"edge",
                             "voice_or_voice_id":"zh-CN-XiaoxiaoNeural",
                             "output_path":"/tmp/ch001.mp3"}}}' \
  | novel-fusion-mcp serve

# 4. Same chapter via ElevenLabs (uses ELEVENLABS_API_KEY env var)
ELEVENLABS_API_KEY=xi-... novel-fusion-mcp serve < request.json
```

## Layout

```
packages/publishing-epub-tts/
├── pyproject.toml
├── fusion-manifest.json           # V1.6 schema 1.0.0, layer L8
├── README.md
├── src/publishing_epub_tts/
│   ├── __init__.py                # lazy re-exports
│   ├── epub.py                    # build + build_metadata + EbooklibNotInstalledError
│   ├── tts_edge.py                # synthesize + synthesize_batch + cache + main + VOICE_CATALOGUE
│   └── tts_elevenlabs.py          # synthesize + list_voices + MissingApiKeyError
└── tests/
    ├── test_epub.py               # W1 contracts (12 → 13 tests with build_metadata pin)
    ├── test_tts_edge.py           # W1 contracts (5 tests)
    ├── test_tts_elevenlabs.py     # W1 contracts (4 tests)
    ├── test_real_epub.py          # W6 real-impl tests (7 tests, skip without ebooklib)
    ├── test_real_tts.py           # W6 real-impl tests (11 tests, edge_tts Communicate mocked)
    ├── test_real_elevenlabs.py    # W7 real-impl tests (7 tests, httpx MockTransport)
    └── fixtures/
        └── sample-chapter.txt
```
