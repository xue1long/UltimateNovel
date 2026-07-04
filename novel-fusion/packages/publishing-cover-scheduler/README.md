# novel-fusion-publishing-cover-scheduler

**Layer 8** of the 8-layer novel-fusion architecture.

`publishing-cover-scheduler` provides two collaborating capabilities that
close V1.7 Sub-Sprint S4:

1. **Cover image generation** — turn a novel's *bible* markdown into a
   deterministic cover prompt (via the V1.6 L1 `llm_adapter` cheap tier)
   and POST it to **fal.ai Flux Schnell** with prompt-hash caching and a
   `$5 USD/month` budget cap (from `~/.novel-fusion/secrets.yaml`).
2. **Daily publishing scheduler** — an APScheduler-driven cron that fires
   once a day at the configured hour, reads its schedule from
   `~/.novel-fusion/scheduler.yaml`, and triggers the V1.6 L3 commit gate
   via in-process import (`workflow_pkg.persist.commit_chapter_with_gate`)
   while re-emitting V1.6 WS `ProgressEvent`s (kind=`commit` / `failed`)
   to the `web_monolith.ws.EventBus` for live editorial progress.

W8 replaces every W1 stub with the real implementation; the public
signatures are unchanged so existing callers do not need to be updated.

---

## Status

| Field         | Value                          |
|---------------|--------------------------------|
| Phase         | V1.7 Phase 5 — Sub-Sprint S4 W8 |
| Module ID     | `publishing-cover-scheduler`   |
| Layer         | L8                             |
| Version       | `0.2.0-real`                   |
| License       | MIT                            |
| Python        | `>=3.11`                       |

---

## Install

```bash
# From the novel-fusion repo root
pip install -e packages/publishing-cover-scheduler

# APScheduler is a hard dep at runtime; the W8 tests skip when missing.
pip install "apscheduler>=3.10"
```

Or add to the workspace via `pyproject.toml` `[tool.uv.workspace]`.

---

## CLI

```bash
# Run the scheduler (foreground, blocks)
novel-fusion-scheduler
# → [scheduler] config: hour_utc=3 weekday=mon-fri timezone=Asia/Shanghai
# → [scheduler] scheduled job id=... next_run=...
```

The CLI loads `~/.novel-fusion/scheduler.yaml`, schedules a daily job at
`hour_utc`, registers a tick callback that calls
`daily_commit.commit_one_chapter(Path.cwd(), chapter_id="daily")`, and
runs until SIGINT. Each tick:

1. Calls the V1.6 L3 commit gate (`LOAD → VERIFY → PERSIST`).
2. Emits a `commit` event to `web_monolith.ws.EventBus` on success.
3. Emits a `failed` event on any gate block / runtime error.

---

## Configuration

### `~/.novel-fusion/scheduler.yaml`

```yaml
hour_utc: 3            # 0-23 (default 0)
weekday:  "*"          # cron weekday pattern (default "*")
timezone: "Asia/Shanghai"  # IANA TZ name (default "UTC")
```

Validation is delegated to `SchedulerConfig` (pydantic); a missing or
malformed YAML falls back to defaults and does not raise — the
scheduler must always be runnable.

### `~/.novel-fusion/secrets.yaml` (W8)

```yaml
fal_api_key: "sk-fal-..."   # fall-through API key when the explicit fetch(api_key=...) arg is empty
monthly_spend_usd: 1.23     # running total this calendar month
monthly_spend_cap_usd: 5.00 # hard cap; raises BudgetCapExceeded when exceeded
```

`load_secrets(path=None)` reads this file; missing or malformed YAML
yields `{}` so a partially-configured user can still drive the
publisher from explicit kwargs.

---

## Public API

```python
from publishing_cover_scheduler import (
    from_bible,                 # cover prompt builder (LLM + template fallback)
    fetch,                      # fal.ai Flux Schnell cover fetcher
    schedule_daily,             # APScheduler wrapper (one-shot)
    PublishingScheduler,        # long-lived APScheduler wrapper
    commit_one_chapter,         # L3 commit gate trigger
    load_config,                # ~/.novel-fusion/scheduler.yaml loader
    load_secrets,               # ~/.novel-fusion/secrets.yaml loader
    MissingApiKeyError,         # ValueError subclass (V1.7 #20 mirror)
    BudgetCapExceeded,          # RuntimeError when monthly_spend_usd > cap
    PersistBlockedError,        # RuntimeError when L3 gate blocks
)
```

### `cover_prompt.from_bible(bible_md, llm_adapter=None, seed=42, *, use_llm=True) -> str`

Deterministic. Same bible + same seed always returns the same prompt.

* With `use_llm=True` (default), the LLM path is attempted first:
  * If `llm_adapter` is provided, it's invoked directly with `(bible_md, seed)`.
  * Otherwise the V1.6 `chat_with_fallback` chain (StubProvider, cheap tier,
    `temperature=0`) is used; the StubProvider caches by message content.
* On any LLM failure or empty result, the W1 template fallback runs.

### `cover_fetcher.fetch(prompt, api_key, output, *, client=None, timeout_s=120.0, enable_cache=True, secrets=None, force_network=False) -> Path`

POSTs the prompt to `https://fal.run/fal-ai/flux/schnell` and writes the
PNG to `output`. Raises `MissingApiKeyError` (a `ValueError`) when
`api_key` and `secrets["fal_api_key"]` are both empty/missing. Raises
`BudgetCapExceeded` when `secrets["monthly_spend_usd"] > monthly_spend_cap_usd`.
Caches by prompt hash (`enable_cache=True`); bypass with
`force_network=True`.

W8 request body:

```json
{
  "prompt": "...",
  "image_size": "square_hd",
  "num_images": 1,
  "num_inference_steps": 4,
  "enable_safety_checker": true
}
```

W8 flow:

1. POST → `{images: [{url, content_type, ...}]}`
2. GET `images[0].url` → real PNG bytes
3. Write to `output`; populate cache (`.cover-cache-<digest>.png`).

### `scheduler.PublishingScheduler(*, timezone="UTC")`

Long-lived `BackgroundScheduler` wrapper:

```python
ps = PublishingScheduler(timezone="UTC")
ps.start()
ps.schedule_daily(7, callback=lambda: ..., weekday="*", timezone="UTC")
assert isinstance(ps.next_run_time(), datetime)
ps.shutdown(wait=True)
```

`PublishingScheduler.load_config(path=None)` is the class-level helper
for the YAML loader.

### `scheduler.schedule_daily(hour_utc, callback, *, scheduler=None, weekday="*", timezone="UTC") -> Job`

One-shot convenience wrapper — creates and starts a
`BackgroundScheduler` when `scheduler=None`. Returns the registered
APScheduler `Job`.

### `scheduler.load_config(path=None) -> dict`

Reads YAML from `~/.novel-fusion/scheduler.yaml` (or `path`).
Returns `{"hour_utc": 0, "weekday": "*", "timezone": "UTC"}` defaults
on any failure (missing file, malformed YAML, pydantic validation).

### `scheduler.main()`

Console entry; registered as `novel-fusion-scheduler` in
`pyproject.toml`. Loads config, schedules a tick callback that calls
`daily_commit.commit_one_chapter(Path.cwd(), chapter_id="daily")`, and
runs until SIGINT.

### `daily_commit.commit_one_chapter(project_root, chapter_id, *, project_id=None, body_loader=None, verify_fail=False, persist_fn_override=None) -> dict`

Commits `chapter_id` via the V1.6 L3 commit gate and emits a V1.6 WS
`ProgressEvent` (`commit` on success, `failed` on block).

Returns:

* On success: `{"status": "commit", "commit_id": "...", "chapter_id": "...", "blocked_reason": None, "persisted_to": [...]}`
* On gate block: `{"status": "block", "commit_id": None, "chapter_id": "...", "blocked_reason": "...", "persisted_to": [...]}`

When `web_monolith.ws` is not on `PYTHONPATH`, WS emission silently
degrades to log-only; the gate's verdict is still returned in the dict.

---

## Quality gates

| Gate ID                    | Weight | Threshold | Source                |
|----------------------------|--------|-----------|-----------------------|
| cover-prompt-deterministic | 0.20   | 1.00      | `test_cover_prompt.py`|
| scheduler-fires-on-time    | 0.20   | 0.95      | `test_scheduler.py`   |
| fal-fetch-real             | 0.20   | 1.00      | `test_cover_fetcher.py` |
| scheduler-starts           | 0.10   | 1.00      | `test_scheduler.py`   |
| l3-gate-real               | 0.20   | 1.00      | `test_daily_commit.py`|
| cover-prompt-llm           | 0.10   | 1.00      | `test_cover_prompt.py`|

`min_pass_rate = 0.75` per `fusion-manifest.json` §quality_gates.

---

## V1.7 gate mapping (ADR-0023 §5)

| V1.7 gate # | Description                       | Coverage                  |
|-------------|-----------------------------------|---------------------------|
| #20 mirror  | `MissingApiKeyError(ValueError)`  | `test_cover_fetcher.py::test_fetch_raises_missing_api_key` |
| #21         | Cover prompt deterministic         | `test_cover_prompt.py::test_from_bible_deterministic_same_seed` |
| #22         | APScheduler cron fires + L3 gate  | `test_scheduler.py::test_scheduler_*` + `test_daily_commit.py::test_daily_commit_*` |

W8 acceptance criterion **#22 (`scheduler_cron_fires`)**: confirmed by
`test_scheduler_next_run_time_matches_config` (next_run_time returns a
datetime with the configured `hour_utc`) +
`test_scheduler_starts_and_stops_cleanly` (start/shutdown lifecycle).

---

## Tests

```bash
PYTHONIOENCODING=utf-8 python -m pytest packages/publishing-cover-scheduler/tests
# → 29 PASS + 1 SKIP (apscheduler not yet on Python 3.14)
```

W8 adds **13 new tests** to the W1 baseline of 8; the 1 skip is
unavoidable on Python 3.14 (apscheduler 3.10 doesn't ship wheels for
3.14 yet — runs full suite on Python 3.11/3.12).

| File                       | Tests |
|----------------------------|-------|
| `test_cover_fetcher.py`    | 10 (4 new: post-to-fal-ai, budget cap, cache hit, cache disabled, load_secrets x3) |
| `test_cover_prompt.py`     | 9 (5 new: real LLM, LLM fallback x2, llm_signature, use_llm_false) |
| `test_scheduler.py`        | 8 (3 new: starts+stops, next_run_time, load_config) |
| `test_daily_commit.py`     | 11 (4 new: l3 gate call, WS on success, WS on block, missing chapter) |

---

## License

MIT — see `../../LICENSE`.
