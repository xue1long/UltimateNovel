# Devloop State Machine — V1.4 Runbook

> **Task**: V1.4 Task #8 — critique loops back to revise instead of proceeding to commit
> **Package**: `workflow-engine` (L3)
> **Files**: `state_machine.py`, `devloop.py`, `commit.py`
> **Tests**: `tests/test_devloop.py`

---

## Overview

The devloop is a feedback mechanism in the chapter workflow that prevents
low-quality drafts from advancing to commit. When `self_review` or `critic_review`
returns a score below the configured threshold, the workflow **loops back to
`revise`** instead of proceeding to `commit`.

```
outline → chapter_plan → draft → self_review → [fail?] → revise → self_review (loop)
                                              → [pass?] → critic_review → [fail?] → revise → critic_review (loop)
                                                                              → [pass?] → commit → ...
```

---

## Configuration

All devloop parameters are in `workflow_pkg/devloop.py` as module-level constants
and `DevloopStatus` constructor kwargs.

### `self_review_max_retries` (default: 3)

Maximum number of times `self_review` can fail (score < threshold) before the
loop is exhausted. When exhausted, the workflow degrades and proceeds to
`critic_review` / `commit`.

```python
from workflow_pkg import create_devloop_tracker

tracker = create_devloop_tracker(
    self_review_max_retries=5,   # allow 5 self-review rounds
    critic_review_max_retries=3,
    score_threshold=0.75,
)
```

### `critic_review_max_retries` (default: 3)

Same as above but for the `critic_review` stage.

### `score_threshold` (default: 0.75)

Minimum composite score (0.0–1.0) required to pass a review stage. Scores
below this trigger a revise loop.

Can be overridden per-call via the `threshold` kwarg to `score_review()`:

```python
verdict, tracker = score_review(tracker, WorkflowState.SELF_REVIEW, 0.68, threshold=0.70)
```

### `devloop_enabled` (default: `True`)

Set to `False` to disable the devloop entirely. When disabled, the workflow
behaves as in V1.3 (linear path without retry loops):

```python
tracker = create_devloop_tracker(devloop_enabled=False)
```

With devloop disabled, `score_review()` always returns `PASS` and increments
no counters.

---

## Per-Project Configuration

For per-project overrides, initialise the tracker once at workflow creation
and carry it through the chapter lifecycle:

```python
from workflow_pkg import create_devloop_tracker, WorkflowState

# At workflow / chapter initialisation
tracker = create_devloop_tracker(
    self_review_max_retries=2,
    critic_review_max_retries=2,
    score_threshold=0.80,
    devloop_enabled=True,
)

# Pass tracker through each review stage
verdict, tracker = score_review(tracker, WorkflowState.SELF_REVIEW, score)
if verdict == ReviewVerdict.PASS:
    # advance to critic_review
elif verdict == ReviewVerdict.REVISE:
    # loop back to revise
elif verdict == ReviewVerdict.EXHAUSTED:
    # degraded commit — log warning, proceed
```

---

## What Happens When Retries Are Exhausted

When a stage exhausts its retry budget:

1. The `degraded` flag is set to `True` on the `DevloopStatus`.
2. The workflow proceeds to the next stage (not halted).
3. The `ChapterCommit` record will have `degraded=True` in its `devloop_summary`.
4. A warning is logged for operator attention.

```python
# Example: self_review exhausted after 3 failures
verdict, tracker = score_review(tracker, WorkflowState.SELF_REVIEW, 0.40)
# verdict == ReviewVerdict.EXHAUSTED
# tracker.degraded == True
# tracker.self_review_retries == 4
```

The workflow then advances to `critic_review`. If `critic_review` also exhausts,
`tracker.exhausted` becomes `True` and the workflow proceeds to `commit` as a
fully-degraded commit.

---

## Disabling Devloop for a Specific Project

There are two levels at which devloop can be disabled:

### Level 1: Per-chapter (runtime)

Set `devloop_enabled=False` when creating the tracker:

```python
tracker = create_devloop_tracker(devloop_enabled=False)
```

All `score_review` calls will return `PASS` regardless of score. The workflow
follows the linear V1.3 path.

### Level 2: Per-package (build-time)

To remove devloop states from the state machine entirely, edit
`workflow_pkg/state_machine.py` and remove `SELF_REVIEW` and `CRITIC_REVIEW`
from `WorkflowState`, then restore the V1.3 `LEGAL_TRANSITIONS` and
`PRE_COMMIT_STATES`. This requires updating the tests in `test_state_machine.py`
and `test_devloop.py` accordingly.

---

## State Machine Reference

### New States (V1.4)

| State | String value | Description |
|---|---|---|
| `SELF_REVIEW` | `"self_review"` | Self-review stage; passes → `critic_review`, fails → `revise` |
| `CRITIC_REVIEW` | `"critic_review"` | Critic-review stage; passes → `quality_gated`, fails → `revise` |

### Legal Transitions (devloop-relevant)

```
REVISED       → {SELF_REVIEW, QUALITY_GATED, COMMITTED, REDO, FAILED}
SELF_REVIEW   → {CRITIC_REVIEW, REVISED, FAILED}
CRITIC_REVIEW → {QUALITY_GATED, REVISED, FAILED}
QUALITY_GATED → {COMMITTED, REDO, FAILED}
```

### Pre-commit States

`COMMITTED` is reachable from: `QUALITY_GATED`, `CRITIC_REVIEW`

(Not from `REVISED` directly — the no-skip doctrine is preserved via the
devloop gate. `REVISED → COMMITTED` is still legal for degraded commits
when both review stages are exhausted.)

---

## Audit Trail

The `devloop_summary()` function produces a JSON-serialisable dict that should
be embedded in the `ChapterCommit.devloop_summary` field:

```python
from workflow_pkg import build_chapter_commit, devloop_summary, reset_devloop_for_commit

commit = build_chapter_commit(
    task_id=task_id,
    chapter_id=chapter_id,
    pre_state=WorkflowState.CRITIC_REVIEW,
    delta=delta,
    foreshadow_transitions=foreshadow,
    lvp_trace=lvp_trace,
    critique_score=tracker.critique_score,
    devloop_summary=devloop_summary(reset_devloop_for_commit(tracker)),
)
```

The summary fields are:

| Field | Type | Description |
|---|---|---|
| `devloop_state` | `str` | `"none"`, `"self_review_loop"`, or `"critic_review_loop"` |
| `self_review_retries` | `int` | Number of self-review failures |
| `critic_review_retries` | `int` | Number of critic-review failures |
| `critique_score` | `float\|null` | Most recent composite score |
| `degraded` | `bool` | `True` if any stage exhausted its retries |
| `exhausted` | `bool` | `True` if both stages exhausted |
| `devloop_enabled` | `bool` | Whether devloop is active |
| `last_review_stage` | `str\|null` | Which stage last produced a score |

---

## Compatibility

- **Pre-V1.4 commit records** have `critique_score=None` and `devloop_summary={}`.
  The `from_dict()` deserialiser handles these gracefully (defaults to `None`/`{}`).
- **Devloop disabled** (`devloop_enabled=False`) makes the workflow behave
  identically to V1.3 (linear path). No changes to other components are needed.
- **The `retry.py` module** (`MAX_REVISE_ROUNDS=3`) is independent of the
  devloop. It controls the `RevisionVerdict` revise loop which is a separate
  concern from the `self_review`/`critic_review` critique loop.
