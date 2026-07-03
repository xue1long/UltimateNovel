# novel-fusion-quality-gate

**Layer 5** of the 8-layer novel-fusion architecture.

> **Phase 1: heuristic stubs. Phase 4: LLM-judge integration for dimensions 1-5.**

8-dimension chapter acceptance gate ported from novelforge-agent, with xt-webnovel-writing 25-rule overlay and autonovel slop-score stub points.

## Status

- **Phase**: 1 (heuristic stubs)
- **Module ID**: `quality-gate`
- **Version**: `0.1.0`
- **License**: MIT

## 8 Dimensions

| # | Dimension            | Evaluator      | Phase |
|---|---|---|---|
| 1 | required_beats       | heuristic      | 1     |
| 2 | narrative_progress   | heuristic      | 1     |
| 3 | character_progress   | heuristic      | 1     |
| 4 | foreshadow_progress  | heuristic      | 1     |
| 5 | bible_consistency    | heuristic      | 1     |
| 6 | prose_rhythm         | heuristic      | 1     |
| 7 | ending_hook          | heuristic      | 1     |
| 8 | repetition           | heuristic      | 1     |

Verdict: `clean` | `revise` | `block`. Default `min_pass_rate` = 0.75.

## References

- Architecture: `docs/architecture/adr/020-novel-fusion-architecture.md`
- Manifest schema: `docs/fusion-manifest.schema.md`
- This module's contract: `fusion-manifest.json`
