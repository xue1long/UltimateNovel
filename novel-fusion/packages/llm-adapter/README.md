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

## V1.7 → V1.8 evolution

**Why the rolled `fusion-manifest.json` hash changed between V1.6 and V1.7.**
V1.6 SHA-256 was `f1fceae6897ca13b`; V1.7 SHA-256 is `75715fe8e6c2bb4e`. Both
snapshots contain the same 23-file tree (11 `.py` source files + 6 egg-info
entries + `tests/fixtures/stub_cache.json` + others). Per-file diff confirms
**every Python source file is byte-identical** between the two snapshots. The
sole difference is one additional entry in `tests/fixtures/stub_cache.json`
(key `ee250589…98b5917a`, model_class=cheap, text=`[stub-cheap:1e75337b03780127] echo: 1 message(s)`).
That entry is the **deterministic persisted response** captured when V1.7 W8
subagent D (`publishing-cover-scheduler`) exercised `cover_prompt.from_bible()`
through the V1.6 `chat_with_fallback` + `StubProvider` path during Gate #21
(`cover_prompt_deterministic_seed`). `StubProvider._persist()` writes the new
cache key (SHA-256 of the message list) to disk on first encounter, so the
fixture file legitimately grows when the package is exercised by a new caller.
No source code changed; no unintended edit (no whitespace, no line-ending
drift) was found.

**Public-API stability contract (preserved across V1.6 → V1.7).** The 28-symbol
`llm_adapter` public surface — `ChatRequest`, `ChatResponse`, `ChatError`,
`ModelClass`, `BaseProvider`, `ProviderAdapter`, `StubProvider`,
`OllamaProvider`, `AnthropicProvider`, `MiniMaxProvider`, `OpenAICompatProvider`,
`PROVIDER_REGISTRY`, `resolve_provider`, `list_provider_ids`, `classify_http_error`,
`route`, `PromptCache`, `get_default_cache`, `reset_default_cache`,
`estimate_cost`, `estimate_cost_total`, `get_soft_cap_usd`, `get_hard_cap_usd`,
`is_over_budget`, `get_pricing_table`, `chat_with_fallback`, `__version__` —
is unchanged. `__version__` remains `"1.0.0"` (bumped from `"0.2.0"` per V2.0.0 / ADR-0027). The single in-package caller
(`publishing-cover-scheduler.cover_prompt._call_v16_adapter`) imports
`llm_adapter` lazily inside a function body, so there is no circular-import
risk and no eager dependency from the L8 layer back into L1. The
`web-monolith/adapters/llm_adapter.py` shim also remains a one-way consumer.

See ADR-0024 §7 (CHANGELOG `[0.2.0-publish]` → "Triggers V1.8" item 5) for
the originating cleanup task; this section is the audit cross-link required
by V1.8.5.