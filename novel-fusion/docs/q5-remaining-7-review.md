# Q5 Remaining 7 Coverage Gaps — Analyzer Review

**Review date**: 2026-07-03
**Reviewer**: skill-evolution-analyzer
**Trigger**: ADR-0003 §11 trigger condition #3 (Q5 remaining 7 reviewed at Phase 1-3 W4 PASS)
**Status**: DRAFT (pending orchestrator sign-off; will lock at W4 checkpoint)
**Scope**: planning + design only. **No rule code, fixtures, or rules.json patches in this document.**

---

## 1. Background

The V1.2 decision-circle (2026-07-03) prioritized 3 of the 10 Q5 coverage gaps (per
`docs/ai-tic-unified-rule-table.md` §5) to land in Phase 1 W2:

1. `character.pronoun-consistency` -- LANDED, SOFT, `scripts/ai_tic_rules/pronoun_consistency.py`
2. `pov.no-mid-chapter-switch` -- LANDED, SOFT, `scripts/ai_tic_rules/pov_no_switch.py`
3. `narrative.moral-ambiguity-required` -- LANDED, SOFT, `scripts/ai_tic_rules/moral_ambiguity.py`

The 7 remaining gaps are deferred to Phase 1-3 W4 PASS and reviewed here. The
review covers: severity, threshold, detection mechanism, implementation + test
effort, runtime cost, user-pain frequency, and conflict risk with the 3
shipped rules and within the 7 themselves. It ranks them and proposes a
landing order across Phase 1 follow-up (W4), Phase 2 (W5-W8), and Phase 3
(W9-W12).

This document is **analysis only** -- per the V1.2 doctrine the analyzer must
not write code, fixtures, or rules.json patches; it produces planning
artifacts that the executor picks up after a new V1.6 decision-circle vote
(per ADR-0003 §11, Phase 4-5 启动前必须新开 1 个 V1.6 decision 投票).

---

## 2. Scoring Rubric (used in §3)

For each of the 7 rules, score on three 1-10 axes:

| Axis | 1 means | 10 means | Weight |
|---|---|---|---|
| `user_freq` | almost never | every long chapter | **40%** |
| `impl_cost_inv` | heavy (LLM-judge + embeddings) | trivial (regex) | **30%** |
| `conflict_inv` | severe FP cascade | zero overlap | **30%** |

Final score = `0.4 * user_freq + 0.3 * impl_cost_inv + 0.3 * conflict_inv`, range [1.0, 10.0].
Ranking is by descending final score.

Effort estimates (hours) cover: pure-function check_*.py + unit tests + 1-2
fixtures + 1 line in `ai-tic-unified-rule-table.md` §2.2 SOFT block + 1 line
in `evolution_factory.novel_fusion.ai_tic_caps` rules.json patch.

---

## 3. Per-Rule Analysis

### 3.1 `dialogue.tag-minimal`

| Field | Value |
|---|---|
| Severity / threshold | **SOFT** / ≤ 3 consecutive dialogue-only paragraphs (`ai_tic_caps.dialogue_tag_minimal.max_consecutive`, default 3) |
| Detection | **hybrid**: paragraph split + dialogue-only classification (matches `「」` / `""` / `''`) |
| Impl effort | **5h** (regex + paragraph classifier) |
| Test fixture | **2.5h** (clean / violation) |
| Runtime | **1-2 ms / chapter** (single pass) |
| User-pain | **HIGH** -- "said John / exclaimed Mary" is one of the most frequently cited AI-tells; ANTI-PATTERNS #11 addresses it indirectly without a concrete count |
| Conflict | **LOW** with `pov.no-mid-chapter-switch` (`***` counts as narration paragraph -- safe to co-exist) |
| **Score** | 8 / 9 / 9 → **8.6** |

### 3.2 `naming.chapter-title-variety`

| Field | Value |
|---|---|
| Severity / threshold | **SOFT** / ≤ 2 chapters with the same first 4-char prefix (`chapter_title_variety.max_prefix_repeat`, default 2) |
| Detection | **regex + hash** (extract titles from outline + rendered chapters; rolling 10-ch window first-4-char hash compare) |
| Impl effort | **7h** (title extractor + clustering) |
| Test fixture | **3.5h** (variety-ok / repeat-2 / repeat-3) |
| Runtime | **2-5 ms / chapter** (cold start 50 ms) |
| User-pain | **MEDIUM** -- only visible in long serial (≥ 20 ch) |
| Conflict | **LOW** with existing rules; isolated dimension; weak cosmetic interaction with `foreshadow.payoff-required` (title-thread id drift) |
| **Score** | 5 / 9 / 9 → **7.4** |

### 3.3 `filler.sensory-gesture-loop`

| Field | Value |
|---|---|
| Severity / threshold | **SOFT** / ≤ 2 sensory+gesture pairs per 500 words (`sensory_gesture_loop.max_pairs_per_500w`, default 2) |
| Detection | **regex** (sensory set: 嗅/听/触/视/味/smell/touch/see/hear/feel + gesture set: 握紧/绷紧/颤抖/grip/clench/tremble within ±10 tokens) |
| Impl effort | **5h** (regex library + proximity check) |
| Test fixture | **2.5h** (ok / loop) |
| Runtime | **2-4 ms / chapter** |
| User-pain | **HIGH** -- CRAFT §6 mentions `Eyes widened`; grip-clench-jaw is a 5-page loop in long serials |
| Conflict | **LOW** with `sensory-tricolon` (HARD, intra-paragraph vs this rule's cross-paragraph) -- complementary |
| **Score** | 7 / 8 / 7 → **7.3** |

### 3.4 `continuity.power-stage-monotonic-or-earned`

| Field | Value |
|---|---|
| Severity / threshold | **HARD** if monotonicity broken; **SOFT** if unflagged jump / stage must be monotonic OR explicit earning event (`领悟 / 突破 / 渡劫 / breakthrough / epiphany`) in the chapter |
| Detection | **hybrid**: regex stage-mention extractor + LLM-judge (implicit stage from action is hard) |
| Impl effort | **14h** (stage ontology + LLM-judge integration + state-diff) |
| Test fixture | **5h** (monotonic / earned-jump / unexplained-jump) |
| Runtime | **50-200 ms / chapter** (LLM-judge dominates) |
| User-pain | **LOW** -- niche to xianxia / xuanhuan / progression genres |
| Conflict | **MEDIUM** -- false-positive risk on legitimate 掉阶; needs LLM-judge; weak overlap with `dialogue.as-you-know-ban` (both about justification) |
| **Score** | 3 / 4 / 5 → **3.9** |

### 3.5 `foreshadow.payoff-required`

| Field | Value |
|---|---|
| Severity / threshold | **HARD** / overdue_rate ≤ `pain.failure_rate_threshold` (= 0.15) per 30-ch window (pain_grade=A trigger per the 30-chapter-overdue logic in `packages/memory/src/memory_pkg/foreshadow.py`) |
| Detection | **L2 query** -- directly invokes `ForeshadowLedger.list_overdue()` / `overdue_rate()` from Phase 1 W2; no new algorithm, just glue + rules.json wiring |
| Impl effort | **5h** (mostly L2 query glue; heavy lifting in `memory_pkg.foreshadow`) |
| Test fixture | **2.5h** (clean / overdue cluster) -- reuse `tests/fixtures/memory/foreshadow_lifecycle.json` |
| Runtime | **5-10 ms / chapter** (state.json + sqlite_ts; no LLM) |
| User-pain | **HIGH** -- "埋线忘收" is a top-3 complaint in long-form AI serial |
| Conflict | **LOW**; L2 owns the lifecycle, this rule enforces terminal-state discipline. **Must coordinate with `memory_pkg.foreshadow`**: consumes ForeshadowLedger API; ADR-014 designates overdue as pain_grade=A |
| **Score** | 8 / 9 / 8 → **8.3** |

### 3.6 `dialogue.as-you-know-ban`

| Field | Value |
|---|---|
| Severity / threshold | **SOFT** / 0 occurrences per chapter (`as_you_know_ban.max_per_chapter`, default 0) |
| Detection | **regex** (zh: `你知道的 / 如你所知 / 你也知道`; en: `as you know / as I'm sure you know / as we both know` + windowed 200+ word info-dump check) |
| Impl effort | **3.5h** (regex + windowed check) |
| Test fixture | **1.5h** (clean / violation) |
| Runtime | **1-2 ms / chapter** |
| User-pain | **MEDIUM-HIGH** -- common AI dialogue pattern; less obvious than tag-overuse but visible in long dialogue scenes |
| Conflict | **LOW**; weak overlap with `continuity.power-stage-monotonic-or-earned` (both about justification) |
| **Score** | 6 / 9 / 8 → **7.5** |

### 3.7 `style.voice-drift-check`

| Field | Value |
|---|---|
| Severity / threshold | **SOFT** / cosine similarity ≥ 0.7 against `bible.voice.md` reference (`voice_drift.min_similarity`, default 0.7) |
| Detection | **hybrid**: extract style vector (sentence-length distribution + 50 most-frequent content-words + paragraph-length distribution) from chapter; cosine vs `bible.voice.md` reference (cached at session start via `hooks/session_start.py`) |
| Impl effort | **18h** (embedding infra + threshold tuning + 50-word TF + reference-vector builder) |
| Test fixture | **6h** (aligned / mild-drift / severe-drift) |
| Runtime | **100-500 ms / chapter** (embedding inference; `vector.py` already exists in L2) |
| User-pain | **LOW-MEDIUM** -- only visible in long serial (≥ 30 ch); subjective symptom "voice feels off" |
| Conflict | **MEDIUM** -- threshold is genre-dependent (网文 vs 严肃文学); 0.7 is heuristic; false positives on intentional style shifts; weak interaction with `pov.no-mid-chapter-switch` (POV switch may legitimately shift voice) |
| Coordination note | **prerequisite blocker**: `bible.voice.md` does not exist in the repo (search: 0 matches); rule cannot land until the file is populated. |
| **Score** | 4 / 3 / 5 → **4.0** |

---

## 4. Priority Ranking

| Rank | rule_id | score | rationale |
|---|---|---|---|
| **1** | `dialogue.tag-minimal` | **8.6** | Visible tell + cheap regex + zero conflict. One of the most cited AI-tells. |
| **2** | `foreshadow.payoff-required` | **8.3** | High user-pain + L2 already does the work + ADR-014 escalation wired. Cheap to ship because Phase 1 W2 built the ledger. |
| **3** | `dialogue.as-you-know-ban` | **7.5** | Cheap regex + visible pattern. Lands together with #1 in W4. |
| **4** | `naming.chapter-title-variety` | **7.4** | Cheap + isolated; only valuable in long serials. Phase 2 W5 candidate. |
| **5** | `filler.sensory-gesture-loop` | **7.3** | Cheap regex; overlaps philosophically with the already-shipped `sensory-tricolon` (HARD). Phase 2 W5 candidate. |
| **6** | `style.voice-drift-check` | **4.0** | High cost (embeddings) + subjective threshold + `bible.voice.md` doesn't exist yet. Phase 3 W11 candidate. |
| **7** | `continuity.power-stage-monotonic-or-earned` | **3.9** | Niche genre + LLM-judge + false-positive risk. Defer to Phase 4+; possibly a L5 8-dim review dim rather than AI-tic SOFT. |

---

## 5. Recommended Landing Order (per Phase)

### 5.1 Phase 1 follow-up (W4)

- **`dialogue.tag-minimal`** (rank 1) -- ship in W4 alongside the 13 checked_rules W4 gate. Pure regex, ≤ 200 lines, follows the `pov_no_switch.py` template. Effort: 7.5h.
- **`dialogue.as-you-know-ban`** (rank 3) -- ship in W4 together. Pure regex, ≤ 150 lines. Effort: 5h.
- **Skip `foreshadow.payoff-required`** in W4 -- it depends on Phase 1 W2 `ForeshadowLedger` landing (PENDING per ADR-0003 §3.5.1). Once W2-A2 lands, it moves to Phase 2 W5. **W4 is the wrong phase for a HARD rule with an upstream dependency**.

### 5.2 Phase 2 (W5-W8)

- **W5**: `foreshadow.payoff-required` (rank 2) -- consume `ForeshadowLedger.list_overdue()`; thin check that returns a violation when `overdue_rate > pain.failure_rate_threshold`. Effort: 7.5h.
- **W5-W6**: `naming.chapter-title-variety` (rank 4) + `filler.sensory-gesture-loop` (rank 5) -- both regex, both ≤ 300 lines. Effort: 18h combined.
- **Skip** the other two in Phase 2; not cost-effective.

### 5.3 Phase 3 (W9-W12)

- **W11** (after hook system + observability is up): `style.voice-drift-check` (rank 6) -- reference vector is built from `bible.voice.md` populated via `hooks/session_start.py`. Effort: 24h. **Prerequisite**: `bible.voice.md` template must exist by W11 entry.
- **Defer `continuity.power-stage-monotonic-or-earned`** to Phase 4 or to L5 8-dim review (where LLM-judge is already integrated per Phase 2 W7 design). Reconsider at V1.6 decision-circle.

---

## 6. Detection Mechanism (Pseudocode for Each Rule)

For each, 5 lines of pseudocode. Style follows the 3 shipped rules
(`pronoun_consistency.py`, `pov_no_switch.py`, `moral_ambiguity.py`):
single pure function, returns `list[dict]` violations, empty = PASS.

### 6.1 `dialogue.tag-minimal`

```
split_chapter_into_paragraphs(text)
classify_each_paragraph_as_dialogue_or_narration(paragraph)   # dialogue = "「」"/"""" wrapped
walk_paragraphs, count consecutive dialogue-only runs
for each run of length > MAX_CONSECUTIVE (= 3), emit violation {position, run_length}
skip: paragraphs with < 50% dialogue ratio (mixed), pure stage-direction
```

### 6.2 `naming.chapter-title-variety`

```
load_outline(outline_path)                                   # outline.md
extract_all_chapter_titles(outline)                          # first line of each # heading
for each new_chapter being checked, extract rendered_title
rolling_window = last_10_titles (cache from previous chapters)
prefix = first_4_chars(title)
if prefix in rolling_window count > MAX_PREFIX_REPEAT (= 2): emit violation
skip: titles shorter than 4 chars, titles that are pure numbers ("第N章")
```

### 6.3 `filler.sensory-gesture-loop`

```
tokenize_chapter_into_words(text)
for each i in range(len(words)):
    if words[i] in SENSORY_VERB_SET and words[i+1..i+10] contains GESTURE_VERB:
        record pair (i, sensory, gesture)
window = 500 chars / ~100 words
if len(pairs in window) > MAX_PAIRS (= 2): emit violation
skip: pairs already caught by `sensory-tricolon` (HARD; de-dup)
```

### 6.4 `continuity.power-stage-monotonic-or-earned`

```
extract_stage_mentions(chapter, stage_ontology)              # regex per stage label (e.g. 筑基/金丹/元婴)
for each character_id in chapter, collect stage_mentions[]
diff_with_previous_chapter_state(character, mentions)
if diff is decreasing (掉阶) without earning_event nearby (±1000 chars):
    flag for LLM-judge review
LLM_judge(prompt=is_this_earned_or_unjustified, chapter_segment)
if LLM says "unjustified": emit HARD violation
skip: diff=0 (no change), diff=increasing (always monotonic-OK)
```

### 6.5 `foreshadow.payoff-required`

```
ledger = ForeshadowLedger(state, sqlite)                     # from memory_pkg.foreshadow
overdue = ledger.list_overdue(current_chapter, window=30)     # existing API
overdue_rate = ledger.overdue_rate(current_chapter, window=30)
if overdue_rate > PAIN_FAILURE_RATE_THRESHOLD (= 0.15):       # rules.json:pain.failure_rate_threshold
    emit HARD violation {overdue_count, overdue_rate, thread_ids=[t.thread_id for t in overdue]}
    emit escalation event to monitor (pain_grade=A)
skip: chapters with no active threads (overdue_rate = 0 by definition)
```

### 6.6 `dialogue.as-you-know-ban`

```
find_dialogue_blocks(text)                                   # spans within quotes
for each dialogue_block:
    if starts_with PHRASE_RE (zh+en as-you-know set):
        if word_count(block) > 200:                          # info-dump threshold
            emit violation {position, phrase, block_word_count}
skip: dialogue blocks < 50 words (debatable cases; not a clean info-dump)
```

### 6.7 `style.voice-drift-check`

```
load_or_build_reference_vector(bible.voice.md_path)           # cached at session start
chapter_vector = extract_style_vector(chapter_text)           # 50 most-frequent content-words + sentence-length histogram + paragraph-length histogram
similarity = cosine_similarity(chapter_vector, reference_vector)
if similarity < MIN_SIMILARITY (= 0.7):
    emit SOFT violation {similarity, threshold, drift_direction=which_axis}
skip: chapters < 500 words (vector too sparse)
```

---

## 7. Conflict Matrix

Cross-rule interactions (`+` complementary, `-` false-positive risk, `0` no overlap):

| | `dialogue.tag-minimal` | `naming.chapter-title-variety` | `filler.sensory-gesture-loop` | `continuity.power-stage` | `foreshadow.payoff-required` | `dialogue.as-you-know-ban` | `style.voice-drift-check` |
|---|---|---|---|---|---|---|---|
| `pronoun-consistency` (L) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `pov.no-mid-chapter-switch` (L) | + (*** breaks dialogue run) | 0 | 0 | 0 | 0 | 0 | - (POV switch shifts voice) |
| `narrative.moral-ambiguity-required` (L) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `foreshadow.payoff-required` | 0 | - (cosmetic; title-thread id drift) | 0 | 0 | -- | 0 | 0 |
| `dialogue.as-you-know-ban` | 0 | 0 | 0 | - (both about justification) | 0 | -- | 0 |
| `style.voice-drift-check` | 0 | 0 | 0 | 0 | 0 | 0 | -- |

(L) = LANDED in Phase 1 W2. Other rows omitted where interaction is `0` on both axes.

**Key interactions:**

- **`dialogue.tag-minimal` + `pov.no-mid-chapter-switch`** (+): `***` scene break counts as a narration paragraph for `dialogue.tag-minimal` purposes. `***` interrupts a dialogue-only run naturally.
- **`style.voice-drift-check` + `pov.no-mid-chapter-switch`** (-, mild): An intentional POV switch across `***` legitimately shifts voice cadence. Mitigation: scope the rule to single-POV chapters, or build the reference vector per-POV-character.
- **`foreshadow.payoff-required` + `naming.chapter-title-variety`** (-, cosmetic): If a chapter title references a foreshadow thread id and the thread is later dropped, the title's prefix may no longer match the narrative. Cosmetic only; no cascade.

**No cascade risks**: rules operate on disjoint dimensions (paragraphs, titles, ledger state, dialogue, vector space). FP clusters bounded to (continuity.power-stage, dialogue.as-you-know-ban) and (style.voice-drift-check, pov.no-mid-chapter-switch); both flagged for LLM-judge disambiguation.

---

## 8. References

- **ADR-0003 §1.2** -- Q5 remaining 7 deferral table (this review's source list)
- **ADR-0003 §11** -- Phase 4-5 trigger conditions (this review is trigger #3)
- **ADR-0003 §3.4** -- W2 priority of the 3 landed rules (template for how to land 3 more)
- **ADR-0003 §3.5.1** -- W2 PENDING status (explains why W4 is the earliest re-prioritization point)
- **ADR-014** (cited) -- pain_grade=A escalation for `foreshadow.payoff-required`
- `docs/ai-tic-unified-rule-table.md` §5 / §2.2 / §5.1 -- 10 缺口 / SOFT table format / 3 already-landed
- `scripts/ai_tic_rules/{pronoun_consistency,pov_no_switch,moral_ambiguity}.py` + `test_3_rules.py` + `__init__.py` -- implementation + test + package-surface templates
- `scripts/observability/telemetry.py` -- `ai_tic_match_rate` 埋点 (4th metric; will need an entry per new rule)
- `packages/memory/src/memory_pkg/foreshadow.py` -- L2 Foreshadow Ledger (consumer for `foreshadow.payoff-required`)
- `packages/memory/src/memory_pkg/vector.py` -- L2 Vector Store (consumer for `style.voice-drift-check` reference vector)
- `novel-fusion/docs/adr/0003-...md` §5.1 -- L5 Quality Gate 8-dim (where `continuity.power-stage...` may end up as a dim instead of AI-tic SOFT)

---

## 9. Newly Identified Gaps (not scored; for V1.6 decision-circle awareness)

Three new candidate gaps surfaced during this review, **out of scope** for the
Q5 remaining 7 set, not ranked here:

1. **`em-dash-overall-cap` ceiling (SOFT, 2/chapter)** -- the rule exists in
   `ai-tic-unified-rule-table.md` §2.2 but has no enforcement in `ai_tic_rules/`.
   The Phase 1 W2 3 rules did not include it. Cheap (1h impl), low impact;
   candidate for Phase 1 W4 small follow-up alongside `dialogue.tag-minimal`.
   *Coverage-drift item, not a new gap.*

2. **`chapter-stats.sentence-length-entropy` (INFO)** -- INFO rule in §2.3 not
   emitted by any current code path. Phase 2 W7 AI-tic engine wiring should add
   as a telemetry-only emission (no reject). *Same category as #1.*

3. **`hook-event.guard-outline-bible-mismatch`** -- if `bible.voice.md` is
   required for `style.voice-drift-check` to work, the L3 hook
   `guard-outline-before-prose` should verify the bible is populated. New rule,
   low cost. *Out of scope for this review.*

These three are logged for the V1.6 decision-circle review per ADR-0003 §11's
requirement that the analyzer re-prioritize at W4 PASS. They are not part of
the Q5 remaining 7 set and have not been scored.

---

## 10. Sign-off Block (placeholder, for orchestrator)

| Field | Status | Date |
|---|---|---|
| Analyzer review | DRAFT | 2026-07-03 |
| Orchestrator sign-off | pending | TBD (W4 PASS) |
| Executor pick-up | pending | TBD (Phase 1 W4 +1 week) |
| V1.6 decision-circle re-vote | pending | TBD (Phase 4 启动前) |

On W4 PASS, orchestrator references §3 and §5 in the W4 checkpoint report.
On V1.6 decision-circle, orchestrator uses §4 ranking + §5 landing order as the proposal baseline.
