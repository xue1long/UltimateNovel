# novel-fusion-llm-adapter

**Layer 1** of the 8-layer novel-fusion architecture.

> **Phase 0 framework stub, Phase 1 pending V1.2 decision-circle vote.**

This package is a framework shell only. Importing it raises `NotImplementedError`.
No business logic is implemented in this stage.

## Status

- **Phase**: 0 (framework stub)
- **Module ID**: `llm-adapter`
- **Version**: `0.1.0-frame`
- **License**: MIT

## What it will become (Phase 1)

A unified async `chat()` interface that normalizes 9 LLM provider protocols
(`ollama`, `azure_openai`, `claude`, ...) into a single return shape
`{tokens_in, tokens_out, latency_ms, model_class}`.

- **Three model classes**: `cheap`, `standard`, `premium`
- **Failure semantics**: same-provider retry → same-class fallback →
  downgrade (premium → standard → cheap) → emit L3 degraded signal.
- **Budget guards**: `cost.budget.per_task_usd_soft_cap`,
  `cost.budget.per_task_usd_hard_cap`.

## References

- Architecture: `docs/architecture/adr/020-novel-fusion-architecture.md`
- Phase 1 design: `docs/architecture/adr/021-novel-fusion-phase1-implementation.md` §2
- Manifest schema: `docs/fusion-manifest.schema.md`
- This module's contract: `fusion-manifest.json`