"""L8 cover image generation + daily publishing scheduler.

Layer 8 of the 8-layer novel-fusion architecture. Sub-Sprint S4 of the V1.7
Phase 5 release (cover image fetcher + APScheduler-driven daily commit).

This W8 release ships the *real* implementation (replacing the W1 stubs):

* :mod:`cover_prompt` — deterministic cover-prompt builder. W8 calls the
  V1.6 L1 ``llm_adapter`` (cheap tier) and falls back to a template on
  provider failure (V1.7 #21 gate).
* :mod:`cover_fetcher` — real fal.ai Flux Schnell fetcher using
  ``httpx.AsyncClient``. Reads the API key + monthly budget from
  ``~/.novel-fusion/secrets.yaml``; prompt-hash cache; ``MissingApiKeyError``
  is a ``ValueError`` (V1.7 #20 mirror).
* :mod:`scheduler` — full APScheduler ``BackgroundScheduler`` wrapper
  with ``start()`` / ``shutdown(wait=True)`` / ``next_run_time()`` and a
  YAML config loader (V1.7 #22 gate).
* :mod:`daily_commit` — in-process call to the V1.6 L3 commit gate
  (``workflow_pkg.persist.commit_chapter_with_gate``). Emits V1.6 WS
  :class:`ProgressEvent` via ``web_monolith.ws`` for live editorial
  progress.

Status
------
* **Phase**: V1.7 W8 (Sub-Sprint S4)
* **Module ID**: ``publishing-cover-scheduler``
* **Version**: ``0.2.0-real``
* **License**: MIT
"""
__version__ = "1.0.0"

from .cover_fetcher import (
    BudgetCapExceeded,
    MissingApiKeyError,
    fetch,
    load_secrets,
)
from .cover_prompt import from_bible
from .daily_commit import PersistBlockedError, commit_one_chapter
from .scheduler import (
    PublishingScheduler,
    SchedulerConfig,
    load_config,
    schedule_daily,
)

__all__ = [
    # cover_prompt
    "from_bible",
    # cover_fetcher
    "fetch",
    "MissingApiKeyError",
    "BudgetCapExceeded",
    "load_secrets",
    # scheduler
    "PublishingScheduler",
    "SchedulerConfig",
    "load_config",
    "schedule_daily",
    # daily_commit
    "commit_one_chapter",
    "PersistBlockedError",
    # package metadata
    "__version__",
]
