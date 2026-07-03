"""Deterministic stub provider for the L1 Provider Adapter.

Returns a cached response for the same ``messages`` input. Used in tests
and as a "no-op" provider when a real LLM must not be called (CI,
replay-style flows, golden tests).

Persistence: responses are stored on disk under
``tests/fixtures/stub_cache.json`` when the env var
``STUB_CACHE_PATH`` is set, otherwise the cache is in-memory only.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import threading
import time
from pathlib import Path

from ..core import BaseProvider, ChatError, ChatRequest, ChatResponse, ModelClass
from ..cost import estimate_cost_total

_DEFAULT_FIXTURE_PATH = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "stub_cache.json"


class StubProvider(BaseProvider):
    """Deterministic stub — same input, same output.

    Args:
        cache_path: Where to persist the cache. ``None`` = in-memory only.
        scripted_responses: Optional list of canned responses; the i-th
            call returns the i-th entry (wraps around). Useful for
            simulating a sequence of outcomes (e.g. failure-then-success)
            in tests.
    """

    provider_id = "stub"

    def __init__(
        self,
        *,
        cache_path: str | os.PathLike[str] | None = None,
        scripted_responses: list[ChatResponse | ChatError] | None = None,
        default_models: dict[ModelClass, str] | None = None,
    ) -> None:
        super().__init__(
            default_models=default_models
            or {
                ModelClass.CHEAP: "stub-cheap",
                ModelClass.STANDARD: "stub-standard",
                ModelClass.PREMIUM: "stub-premium",
            }
        )
        env_path = os.environ.get("STUB_CACHE_PATH")
        if cache_path is not None:
            self._path = Path(cache_path)
        elif env_path:
            self._path = Path(env_path)
        else:
            self._path = _DEFAULT_FIXTURE_PATH
        self._lock = threading.Lock()
        self._cache: dict[str, dict] = self._load()
        self._scripted = list(scripted_responses or [])
        self._call_count = 0
        self._script_lock = asyncio.Lock()

    # ---- ProviderAdapter surface ----------------------------------------

    def supports(self, model_id: str) -> bool:
        return True  # stub accepts everything

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError:
        async with self._script_lock:
            idx = self._call_count
            self._call_count += 1

        # If a scripted response is queued, return it directly.
        if self._scripted:
            scripted = self._scripted[idx % len(self._scripted)]
            # Patch only model_used (so the response names the actual provider
            # config) and provider (for errors). We deliberately preserve the
            # scripted model_class so the fallback chain's stage-3 downgrade
            # is observable by the caller.
            if isinstance(scripted, ChatResponse):
                return scripted.model_copy(
                    update={
                        "model_used": self.model_for(req.model_class),
                    }
                )
            return scripted.model_copy(update={"provider": self.provider_id})

        # Otherwise, return the deterministic canned response.
        model = self.model_for(req.model_class)
        t0 = time.perf_counter()
        key = self._key(req)
        with self._lock:
            cached = self._cache.get(key)
            if cached is None:
                cached = self._make_cached(req, model)
                self._cache[key] = cached
                self._persist()

        latency_ms = self._now_ms(t0)
        # `cached` already contains latency_ms=0 (from _make_cached) — patch
        # the field rather than re-passing it as a kwarg.
        return ChatResponse(**{**cached, "latency_ms": latency_ms})

    # ---- introspection --------------------------------------------------

    @property
    def call_count(self) -> int:
        return self._call_count

    def reset(self) -> None:
        with self._lock:
            self._cache.clear()
            self._call_count = 0
            self._scripted.clear()
            self._persist()

    # ---- internals ------------------------------------------------------

    @staticmethod
    def _key(req: ChatRequest) -> str:
        blob = json.dumps(
            {"messages": req.messages, "model_class": req.model_class.value},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def _make_cached(self, req: ChatRequest, model: str) -> dict:
        messages_blob = json.dumps(req.messages, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(messages_blob.encode("utf-8")).hexdigest()[:16]
        text = (
            f"[stub-{req.model_class.value}:{digest}] "
            f"echo: {len(req.messages)} message(s)"
        )
        tokens_in = max(1, len(req.messages) * 8)
        tokens_out = 16
        cost_usd = estimate_cost_total(
            self.provider_id, req.model_class, tokens_in, tokens_out
        )
        return ChatResponse(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=0,  # filled in by caller
            model_used=model,
            model_class=req.model_class,
            cost_usd=cost_usd,
            cache_hit=False,
        ).model_dump()

    def _load(self) -> dict[str, dict]:
        if not self._path.is_file():
            return {}
        try:
            with self._path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {}

    def _persist(self) -> None:
        if not self._path:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=2, sort_keys=True, ensure_ascii=False)
        except OSError:
            # Persistence is best-effort; failure should not break the chat call.
            pass


__all__ = ["StubProvider"]
