# novel-fusion-workflow-engine

**Layer 3** of the 8-layer novel-fusion architecture.

> **Phase 0 framework stub, Phase 1 pending V1.2 decision-circle vote.**

This package is a framework shell only. Importing it raises `NotImplementedError`.
No business logic is implemented in this stage.

## Status

- **Phase**: 0 (framework stub)
- **Module ID**: `workflow-engine`
- **Version**: `0.1.0-frame`
- **License**: MIT

## What it will become (Phase 1)

An 11-state workflow machine that drives one novel-writing chapter end-to-end:

```
draft -> outline -> bible -> planted -> drafted ->
revised -> quality_gated -> committed | redo -> (loop) -> archived
```

Plus two operation primitives:

- **commit()** — freeze a chapter as immutable; emit `chapter.committed` event
  to the L2 memory time-series; advance state machine.
- **redo()** — rewind to a previous state machine node (typically
  `drafted` or `revised`) while keeping canon and foreshadow intact.

`persist()` and `retry()` round out the persistence and fault-tolerance
primitives.

## References

- Architecture: `docs/architecture/adr/020-novel-fusion-architecture.md`
- Phase 1 design: `docs/architecture/adr/021-novel-fusion-phase1-implementation.md` §4
- Manifest schema: `docs/fusion-manifest.schema.md`
- This module's contract: `fusion-manifest.json`