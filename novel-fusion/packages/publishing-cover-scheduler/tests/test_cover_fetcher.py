"""Tests for ``publishing_cover_scheduler.cover_fetcher`` (V1.7 W8 — real fal.ai)."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from publishing_cover_scheduler.cover_fetcher import (
    BudgetCapExceeded,
    MissingApiKeyError,
    fetch,
    load_secrets,
)


# A 1x1 transparent PNG (the smallest legal PNG). Used as the "remote image"
# bytes in mocked fal.ai downloads so the on-disk artifact round-trips.
_TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000d49444154789c636060000000040001a77c4f9a0000000049454e44ae"
    "426082"
)


def _mock_transport(
    *,
    image_payload: dict | None = None,
    image_status: int = 200,
    image_bytes: bytes | None = _TINY_PNG,
    fail_post: bool = False,
) -> httpx.MockTransport:
    """Build an :class:`httpx.MockTransport` mimicking the real fal.ai endpoint.

    Sequences:
    * POST → returns ``image_payload`` (200).
    * GET (download) → returns ``image_bytes`` with status ``image_status``.

    Set ``fail_post=True`` to have the POST return 500 instead — used by
    the budget / cache tests that don't expect a network round-trip.
    """

    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        if request.method == "POST":
            if fail_post:
                return httpx.Response(500, json={"error": "simulated outage"})
            return httpx.Response(image_status or 200, json=image_payload or {})
        # GET → serve the actual PNG bytes.
        return httpx.Response(image_status, content=image_bytes or _TINY_PNG)

    # Expose the captured dict so individual tests can inspect request shape.
    handler.__dict__["captured"] = captured  # type: ignore[attr-defined]
    return httpx.MockTransport(handler)


def _make_fetcher_payload() -> dict:
    """Build the canonical fal.ai response payload used by most tests."""
    return {
        "images": [
            {
                "url": "https://fal.ai/cdn/abc123.png",
                "content_type": "image/png",
                "width": 1024,
                "height": 1024,
            }
        ],
        "seed": 42,
        "has_nsfw_concepts": [False],
        "prompt": "Cover art for: Veyra at the Lantern Gate.",
    }


# ---------------------------------------------------------------------------
# W1 contract — preserved
# ---------------------------------------------------------------------------


def test_fetch_raises_missing_api_key(tmp_path: Path) -> None:
    """V1.7 #20 mirror: empty api_key raises ``MissingApiKeyError`` (a ValueError)."""
    out = tmp_path / "cover.png"
    with pytest.raises(MissingApiKeyError):
        fetch("a cover prompt", api_key="", output=out)
    # Must also be a ValueError per ADR-0023 §5.
    with pytest.raises(ValueError):
        fetch("a cover prompt", api_key="   ", output=out)


def test_fetch_writes_image_bytes_when_mocked(tmp_path: Path) -> None:
    """W8 contract: real HTTP path via ``MockTransport`` writes the PNG bytes."""
    payload = _make_fetcher_payload()
    transport = _mock_transport(image_payload=payload)
    client = httpx.Client(transport=transport)
    out = tmp_path / "cover.png"
    result = fetch(
        "Cover art for: Veyra at the Lantern Gate.",
        api_key="test-key",
        output=out,
        client=client,
        force_network=True,
    )
    assert result == out
    # Real PNG bytes written (not the W1 placeholder).
    assert out.read_bytes() == _TINY_PNG
    meta = out.with_suffix(out.suffix + ".meta.json")
    assert meta.exists()
    assert json.loads(meta.read_text(encoding="utf-8")) == payload


# ---------------------------------------------------------------------------
# W8-1: real fal.ai request shape (MockTransport)
# ---------------------------------------------------------------------------


def test_cover_fetch_real_post_to_fal_ai(tmp_path: Path) -> None:
    """MockTransport verifies the W8 request: URL, headers, body shape.

    Asserts:
    * POST to https://fal.run/fal-ai/flux/schnell
    * Authorization: Key <api_key>
    * Content-Type: application/json
    * body has prompt + image_size=square_hd + num_images=1
      + num_inference_steps=4
    * The image URL is GET'd and the bytes written to disk.
    """
    payload = _make_fetcher_payload()
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        if request.method == "POST":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, content=_TINY_PNG)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    out = tmp_path / "cover.png"
    fetch(
        "Cover art: Veyra at the Lantern Gate.",
        api_key="sk-fal-test-key",
        output=out,
        client=client,
        force_network=True,
    )
    post = captured["POST"]
    assert post.url.host == "fal.run"
    assert post.url.path == "/fal-ai/flux/schnell"
    assert post.headers["Authorization"] == "Key sk-fal-test-key"
    assert post.headers["Content-Type"] == "application/json"
    body = json.loads(post.content)
    assert body["prompt"] == "Cover art: Veyra at the Lantern Gate."
    assert body["image_size"] == "square_hd"
    assert body["num_images"] == 1
    assert body["num_inference_steps"] == 4
    # Image GET happened.
    assert "GET" in captured
    assert captured["GET"].url.host == "fal.ai"
    # Output file holds the real PNG bytes.
    assert out.read_bytes() == _TINY_PNG


# ---------------------------------------------------------------------------
# W8-1: budget cap
# ---------------------------------------------------------------------------


def test_cover_fetch_budget_cap_enforced(tmp_path: Path) -> None:
    """``secrets['monthly_spend_usd'] > cap`` raises ``BudgetCapExceeded``.

    No HTTP call should happen — the cap check fires *before* the request.
    """
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        return httpx.Response(200, json=_make_fetcher_payload())

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    secrets = {"monthly_spend_usd": 9.99, "monthly_spend_cap_usd": 5.00}
    out = tmp_path / "cover.png"
    with pytest.raises(BudgetCapExceeded) as excinfo:
        fetch(
            "Cover art",
            api_key="sk-test",
            output=out,
            client=client,
            secrets=secrets,
            force_network=True,
        )
    assert excinfo.value.spent_usd == 9.99
    assert excinfo.value.cap_usd == 5.00
    # No HTTP traffic should have occurred.
    assert not captured


# ---------------------------------------------------------------------------
# W8-1: cache
# ---------------------------------------------------------------------------


def test_cover_fetch_cache_hit_returns_existing(tmp_path: Path) -> None:
    """When a cached PNG exists for the prompt, the second call short-circuits.

    Strategy: run ``fetch`` once (with ``force_network=True``) to populate the
    cache, then run it again *without* ``force_network`` and verify that no
    HTTP traffic is generated on the second pass.
    """
    payload = _make_fetcher_payload()
    captured: dict[str, httpx.Request] = {}
    fail_after: list[bool] = [False]

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        if request.method == "POST":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, content=_TINY_PNG)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    out = tmp_path / "cover.png"

    # Prime the cache.
    fetch(
        "Cached cover prompt",
        api_key="sk-test",
        output=out,
        client=client,
        force_network=True,
    )
    assert "POST" in captured
    captured.clear()

    # Second call should be a cache hit.
    out2 = tmp_path / "cover-2.png"
    fetch(
        "Cached cover prompt",
        api_key="sk-test",
        output=out2,
        client=client,
        # No force_network.
    )
    # Cache hit → no HTTP at all.
    assert not captured
    # The second output exists and has the real PNG bytes (cache copy).
    assert out2.exists()
    assert out2.read_bytes() == _TINY_PNG


def test_cover_fetch_cache_disabled_skips_cache(tmp_path: Path) -> None:
    """``enable_cache=False`` bypasses the cache entirely."""
    payload = _make_fetcher_payload()
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        if request.method == "POST":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, content=_TINY_PNG)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    out = tmp_path / "cover.png"
    fetch(
        "Cached cover prompt",
        api_key="sk-test",
        output=out,
        client=client,
        enable_cache=False,
        force_network=True,
    )
    # Even though we're asking for the same prompt twice in a row, the
    # second pass should not have a cache file to hit.
    captured.clear()
    out2 = tmp_path / "cover-2.png"
    fetch(
        "Cached cover prompt",
        api_key="sk-test",
        output=out2,
        client=client,
        enable_cache=False,
        force_network=True,
    )
    assert "POST" in captured


# ---------------------------------------------------------------------------
# W8-1: secrets loading
# ---------------------------------------------------------------------------


def test_load_secrets_missing_file_returns_empty(tmp_path: Path) -> None:
    """``load_secrets`` returns ``{}`` when the secrets file is absent."""
    assert load_secrets(path=tmp_path / "missing.yaml") == {}


def test_load_secrets_malformed_yaml_returns_empty(tmp_path: Path) -> None:
    """``load_secrets`` returns ``{}`` when the file is unparseable YAML."""
    bad = tmp_path / "secrets.yaml"
    bad.write_text("[unterminated", encoding="utf-8")
    assert load_secrets(path=bad) == {}


def test_load_secrets_valid_yaml(tmp_path: Path) -> None:
    """``load_secrets`` returns the parsed dict for well-formed YAML."""
    sf = tmp_path / "secrets.yaml"
    sf.write_text(
        "fal_api_key: sk-fal-xxx\n"
        "monthly_spend_usd: 1.23\n"
        "monthly_spend_cap_usd: 5.0\n",
        encoding="utf-8",
    )
    loaded = load_secrets(path=sf)
    assert loaded["fal_api_key"] == "sk-fal-xxx"
    assert loaded["monthly_spend_usd"] == 1.23
    assert loaded["monthly_spend_cap_usd"] == 5.0


def test_fetch_falls_back_to_secrets_api_key_when_explicit_empty(tmp_path: Path) -> None:
    """``api_key=""`` + ``secrets['fal_api_key']='sk-x'`` → uses ``sk-x``."""
    payload = _make_fetcher_payload()
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[request.method] = request
        if request.method == "POST":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, content=_TINY_PNG)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    secrets = {"fal_api_key": "sk-from-secrets"}
    out = tmp_path / "cover.png"
    fetch(
        "Cover",
        api_key="",
        output=out,
        client=client,
        secrets=secrets,
        force_network=True,
    )
    assert captured["POST"].headers["Authorization"] == "Key sk-from-secrets"
