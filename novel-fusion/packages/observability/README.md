# novel-fusion-observability

4-artifact observability layer for novel-fusion (Phase 3 W11). Stdlib-only.

Writes the four NovelClaw contract artifacts:
- `progress.log` (JSONL, per state transition — L3 writer)
- `worker.log` (JSONL, per LLM call — L1 writer)
- `chapters/.versions/<chapter_id>/` (pre-revision snapshot — L2 writer)
- `status.json` (latest snapshot — L3 writer)

Each submodule exposes a typed `write(...)` (or builder `record(...)`) that
validates the payload, persists the artifact, and returns the path.
