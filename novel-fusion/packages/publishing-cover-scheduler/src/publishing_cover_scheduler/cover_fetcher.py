"""fal.ai Flux Schnell cover fetcher (V1.7 #20 mirror).

W8 ships the real ``httpx``-based implementation:

* POSTs the cover prompt to ``https://fal.run/fal-ai/flux/schnell``.
* Authorization header ``Key <api_key>``; body shape::

      {prompt, image_size: "square_hd", num_images: 1,
       num_inference_steps: 4, enable_safety_checker: True}

* Downloads the first image URL in ``images[0]["url"]`` to the output path.
* Optional budget cap — refuses to call if ``~/.novel-fusion/secrets.yaml``
  reports ``monthly_spend > $5``.
* Optional prompt-hash cache — re-using the same prompt short-circuits to the
  on-disk PNG and skips the HTTP call entirely.

Public surface
--------------
* :func:`fetch` — POST prompt to fal.ai, write PNG to *output*, return Path.
* :exc:`MissingApiKeyError` — raised when *api_key* is empty/missing.

Why :exc:`MissingApiKeyError` is a :class:`ValueError`
-----------------------------------------------------
The S3 (EPUB + TTS) subagent raises the same exception type on the same
condition; mirror ensures both sub-sprints have identical surface so a
caller can ``except ValueError`` once and catch both. ADR-0023 §5 marks
this as the V1.7 #20 mirror.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
import yaml

__all__ = ["MissingApiKeyError", "BudgetCapExceeded", "fetch", "load_secrets"]


class MissingApiKeyError(ValueError):
    """Raised when the fal.ai API key is empty or missing.

    Inherits from :class:`ValueError` so callers can catch it via either the
    specific type or the broader ``ValueError`` umbrella. This mirrors the
    EPUB + TTS subagent (S3) which raises the same exception type.
    """

    def __init__(self, message: str = "fal.ai api_key is required (empty)") -> None:
        super().__init__(message)


class BudgetCapExceeded(RuntimeError):
    """Raised when the configured monthly spend cap has been exceeded.

    Distinct from :class:`MissingApiKeyError` because the condition is a
    guard rail, not a misconfiguration.
    """

    def __init__(self, spent_usd: float, cap_usd: float) -> None:
        super().__init__(
            f"monthly spend ${spent_usd:.2f} exceeds the ${cap_usd:.2f} cap; "
            f"raise the cap or wait until next calendar month"
        )
        self.spent_usd = spent_usd
        self.cap_usd = cap_usd


# Default USD cap; overridable via the W8 budget checks.
DEFAULT_MONTHLY_SPEND_CAP_USD = 5.0

_FAL_ENDPOINT = "https://fal.run/fal-ai/flux/schnell"
_SECRETS_PATH = Path.home() / ".novel-fusion" / "secrets.yaml"


def _prompt_hash(prompt: str) -> str:
    """Stable 16-char hex digest of *prompt* for cache keying."""
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


def _build_request(prompt: str) -> dict[str, Any]:
    """Build the fal.ai Flux Schnell request body.

    ADR-0023 §5 mandate: ``image_size=square_hd``, ``num_images=1``,
    ``num_inference_steps=4`` (Schnell is a 1-4 step distilled model —
    4 steps hits the sweet spot for "fast draft" quality).
    """
    return {
        "prompt": prompt,
        "image_size": "square_hd",
        "num_images": 1,
        "num_inference_steps": 4,
        "enable_safety_checker": True,
    }


def load_secrets(path: Path | str | None = None) -> dict[str, Any]:
    """Load ``~/.novel-fusion/secrets.yaml``.

    Returns an empty dict when the file is missing or malformed — secrets
    loading is *best-effort* so a partially-configured user can still run
    tests by passing *api_key* explicitly.

    Supported keys::

        fal_api_key: "..."              # str (fallback when fetch() receives no api_key)
        monthly_spend_usd: 0.42         # float (running total this calendar month)
        monthly_spend_cap_usd: 5.00     # float (overrides DEFAULT_MONTHLY_SPEND_CAP_USD)
    """
    cfg_path = Path(path) if path is not None else _SECRETS_PATH
    if not cfg_path.is_file():
        return {}
    try:
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _resolve_budget(
    secrets: dict[str, Any],
    cap_path: str = "monthly_spend_cap_usd",
    spent_path: str = "monthly_spend_usd",
) -> tuple[float, float]:
    """Return ``(spent_usd, cap_usd)`` for the budget check.

    Values default to ``0.0`` and :data:`DEFAULT_MONTHLY_SPEND_CAP_USD` when
    not configured. Both are coerced through ``float(...)`` so YAML string
    variants like ``"5"`` work.
    """
    try:
        cap_usd = float(secrets.get(cap_path, DEFAULT_MONTHLY_SPEND_CAP_USD))
    except (TypeError, ValueError):
        cap_usd = DEFAULT_MONTHLY_SPEND_CAP_USD
    try:
        spent_usd = float(secrets.get(spent_path, 0.0))
    except (TypeError, ValueError):
        spent_usd = 0.0
    return spent_usd, cap_usd


def _cache_paths(output: Path, digest: str) -> tuple[Path, Path]:
    """Return ``(png_path, meta_path)`` for the cached cover image.

    Names the sidecar files with the prompt digest so identical prompts
    re-use the same on-disk bytes regardless of the ``output`` path the
    caller requested.
    """
    parent = output.parent
    return (
        parent / f".cover-cache-{digest}.png",
        parent / f".cover-cache-{digest}.meta.json",
    )


def fetch(
    prompt: str,
    api_key: str,
    output: Path,
    *,
    client: httpx.Client | None = None,
    timeout_s: float = 120.0,
    enable_cache: bool = True,
    secrets: dict[str, Any] | None = None,
    force_network: bool = False,
) -> Path:
    """Fetch a cover image for *prompt* and write it to *output*.

    Parameters
    ----------
    prompt:
        Cover prompt (typically built by :func:`cover_prompt.from_bible`).
    api_key:
        fal.ai API key. When empty, falls back to ``secrets["fal_api_key"]``.
    output:
        Destination filesystem path for the PNG.
    client:
        Optional pre-configured :class:`httpx.Client` (W8 tests inject a
        ``MockTransport`` here; production code passes ``None`` and the
        function creates a real client with ``timeout_s``).
    timeout_s:
        Network timeout in seconds. fal.ai generation can be slow during
        peak load — 120s is the default budget per call.
    enable_cache:
        When ``True`` (default), an existing PNG for the same prompt hash is
        reused (copy-on-cache-hit). Set ``False`` to disable caching.
    secrets:
        Optional secrets dict (from :func:`load_secrets`). When ``None`` the
        function loads from ``~/.novel-fusion/secrets.yaml`` itself.
    force_network:
        When ``True``, the cache is bypassed entirely so tests can exercise
        the HTTP path with a ``MockTransport`` even after a prior run wrote
        a cache file.

    Returns
    -------
    Path
        The resolved *output* path.

    Raises
    ------
    MissingApiKeyError
        When ``api_key`` (and the secrets fallback) is empty / missing.
        Inherits :class:`ValueError`.
    BudgetCapExceeded
        When the configured monthly spend has already exceeded the cap.
    httpx.HTTPError
        On network/transport failure or non-2xx status.
    """
    secrets = load_secrets() if secrets is None else secrets

    # V1.9 / ADR-0026 — every cover fetcher invocation is recorded so
    # the dashboard can show cache-hit ratio.  The histogram captures
    # the wall-clock from this point to the final write (cache hit
    # should be sub-10ms; cold network call should be ~1-5s).
    fetch_t0 = time.monotonic()
    success = False
    cache_hit = False
    try:
        try:
            from web_monolith.observability import (
                record_cover_fetcher_call,
            )
            record_cover_fetcher_call()
        except Exception:  # noqa: BLE001
            pass

        # 1) Resolve the API key (explicit > secrets fallback).
        resolved_key = (api_key or "").strip() or str(secrets.get("fal_api_key") or "").strip()
        if not resolved_key:
            raise MissingApiKeyError()

        # 2) Enforce the budget cap before doing any work.
        spent_usd, cap_usd = _resolve_budget(secrets)
        if spent_usd > cap_usd:
            raise BudgetCapExceeded(spent_usd, cap_usd)

        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)

        # 3) Cache short-circuit (off when force_network=True).
        digest = _prompt_hash(prompt)
        cached_png, cached_meta = _cache_paths(output, digest) if enable_cache else (output, output)
        if enable_cache and not force_network and cached_png.exists():
            # Copy cached PNG bytes to the requested output path; cheap on POSIX,
            # fall back to read+write on platforms where hardlink is unavailable.
            try:
                data = cached_png.read_bytes()
                output.write_bytes(data)
                if cached_meta.exists():
                    output.with_suffix(output.suffix + ".meta.json").write_bytes(
                        cached_meta.read_bytes()
                    )
                cache_hit = True
                success = True
                try:
                    from web_monolith.observability import (
                        record_cover_cache_hit,
                        record_publishing_duration,
                        record_publishing_event,
                    )
                    record_cover_cache_hit()
                    record_publishing_duration(
                        kind="cover", package="publishing-cover-scheduler",
                        seconds=max(0.0, time.monotonic() - fetch_t0),
                    )
                    record_publishing_event(
                        kind="cover", package="publishing-cover-scheduler",
                        success=True,
                    )
                except Exception:  # noqa: BLE001
                    pass
                # V1.8 / ADR-0024 §6 — emit ``cover-fetched`` on cache hit too
                # so the dashboard can show cache-hit rates.
                try:
                    from web_monolith.ws import emit_publishing_event
                    emit_publishing_event(
                        "cover-fetched",
                        project_id="*",
                        chapter_id="*",
                        payload={
                            "prompt_hash": digest,
                            "output_path": str(output),
                            "budget_remaining": max(0.0, cap_usd - spent_usd),
                            "cache_hit": True,
                        },
                    )
                except Exception:  # noqa: BLE001
                    pass
                return output
            except OSError:
                # Cache read failed — fall through to the live network call.
                pass

        headers = {
            "Authorization": f"Key {resolved_key}",
            "Content-Type": "application/json",
        }
        body = _build_request(prompt)

        owns_client = client is None
        if owns_client:
            client = httpx.Client(timeout=httpx.Timeout(timeout_s))

        try:
            # POST prompt → {images: [{url, content_type, ...}]}
            resp = client.post(_FAL_ENDPOINT, headers=headers, json=body)
            resp.raise_for_status()
            payload = resp.json()
        finally:
            if owns_client:
                client.close()

        images = payload.get("images") if isinstance(payload, dict) else None
        if not images:
            raise RuntimeError("fal.ai response missing 'images' list")

        image_url = images[0].get("url") if isinstance(images[0], dict) else None
        if not image_url:
            raise RuntimeError("fal.ai response missing 'images[0].url'")

        # 4) Download the image bytes (HTTP GET). Use a fresh short-timeout client
        # when the caller didn't supply one — fal.ai CDN is normally fast.
        download_client = None
        if owns_client:
            download_client = httpx.Client(timeout=httpx.Timeout(min(timeout_s, 60.0)))
        try:
            if download_client is not None:
                image_resp = download_client.get(image_url)
            else:
                image_resp = client.get(image_url)
            image_resp.raise_for_status()
            png_bytes = image_resp.content
        finally:
            if download_client is not None:
                download_client.close()

        # 5) Persist to the requested output path; populate cache when enabled.
        output.write_bytes(png_bytes)
        meta_path = output.with_suffix(output.suffix + ".meta.json")
        meta_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        if enable_cache:
            try:
                cached_png.write_bytes(png_bytes)
                cached_meta.write_text(
                    meta_path.read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
            except OSError:
                # Cache write failure is non-fatal (read-only FS, permission, ...).
                pass

        success = True
        # V1.9 / ADR-0026 — record wall-clock + success counter for the
        # cold network path so the Grafana dashboard has the canonical
        # "Cover Fetch P95 Duration" series.
        try:
            from web_monolith.observability import (
                record_publishing_duration,
                record_publishing_event,
            )
            record_publishing_duration(
                kind="cover", package="publishing-cover-scheduler",
                seconds=max(0.0, time.monotonic() - fetch_t0),
            )
            record_publishing_event(
                kind="cover", package="publishing-cover-scheduler",
                success=True,
            )
        except Exception:  # noqa: BLE001
            pass

        # V1.8 / ADR-0024 §6 — emit ``cover-fetched`` so the editorial
        # dashboard shows cover progress.  Lazy import + broad except so
        # a missing web_monolith never breaks the cover fetch.
        try:
            from web_monolith.ws import emit_publishing_event
            emit_publishing_event(
                "cover-fetched",
                project_id="*",
                chapter_id="*",
                payload={
                    "prompt_hash": digest,
                    "output_path": str(output),
                    "budget_remaining": max(0.0, cap_usd - spent_usd),
                    "cache_hit": False,
                },
            )
        except Exception:  # noqa: BLE001
            pass

        return output
    finally:
        # Failure path — if success never flipped, log it so the
        # ``PublishingPipelineFailure`` alert can fire.
        if not success:
            try:
                from web_monolith.observability import (
                    record_publishing_duration,
                    record_publishing_event,
                )
                record_publishing_duration(
                    kind="cover", package="publishing-cover-scheduler",
                    seconds=max(0.0, time.monotonic() - fetch_t0),
                )
                record_publishing_event(
                    kind="cover", package="publishing-cover-scheduler",
                    success=False,
                )
            except Exception:  # noqa: BLE001
                pass
