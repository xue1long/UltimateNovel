# novel-fusion-memory

**Layer 2** of the 8-layer novel-fusion architecture.

> **Phase 0 framework stub, Phase 1 pending V1.2 decision-circle vote.**

This package is a framework shell only. Importing it raises `NotImplementedError`.
No business logic is implemented in this stage.

## Status

- **Phase**: 0 (framework stub)
- **Module ID**: `memory`
- **Version**: `0.1.0-frame`
- **License**: MIT

## What it will become (Phase 1)

A five-tier unified memory store that backs every novel-writing session:

| Tier | Backing store | Purpose |
|---|---|---|
| `state`    | in-memory dict + JSON snapshot | current run state, atomic write through `.bak` |
| `sqlite_ts`| append-only SQLite              | event-sourced time-series (chapters, beats, revisions) |
| `canon`    | structured JSON                 | story bible, characters, outline, immutable facts |
| `vector`   | embedding index                 | semantic recall across chapters and canon |
| `foreshadow` | structured JSON ledger        | planted / building / paid / dropped / overdue threads |

All writes go through `atomic_write()` (temp-file + fsync + rename) so a crash
mid-write never corrupts canon or the foreshadow ledger.

## References

- Architecture: `docs/architecture/adr/020-novel-fusion-architecture.md`
- Phase 1 design: `docs/architecture/adr/021-novel-fusion-phase1-implementation.md` §3
- Manifest schema: `docs/fusion-manifest.schema.md`
- This module's contract: `fusion-manifest.json`