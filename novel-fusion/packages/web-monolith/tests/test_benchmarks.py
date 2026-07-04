"""V2.2 task 2 — performance benchmark suite (pytest-benchmark).

ADR-0022 §6.1 acceptance: ``10_000_chapter_fixture < 60s``.  This
suite measures every hot path so V2.2 regressions surface in CI.

Constraint
----------
``pytest-benchmark`` is OPTIONAL.  The whole module is gated behind
``pytest.importorskip("pytest_benchmark")`` so a fresh dev install
without the dep collects 0 tests instead of failing on import.

When the dep IS installed each benchmark carries a stable ``group``
+ ``extra_info`` so ``pytest-benchmark``'s compare-mode can diff
runs across V2.2.x releases.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest

# Graceful skip when the optional dep is missing — see constraint.
pytest_benchmark = pytest.importorskip("pytest_benchmark")

from web_monolith.adapters.memory_cache import MemoryCache  # noqa: E402
from web_monolith.adapters.memory_persistent import (  # noqa: E402
    PersistentMemoryAdapter,
    PROJECTS_ROOT,
)
from web_monolith.audit.emitter import AuditEmitter  # noqa: E402
from web_monolith.audit.store import AuditStore  # noqa: E402
from web_monolith.updater.config import UpdaterConfig  # noqa: E402
from web_monolith.updater.manifest import UpdateManifest  # noqa: E402
from web_monolith.updater.manifest_signer import (  # noqa: E402
    sign_manifest,
    verify_manifest,
)
from web_monolith.updater.s3_source import S3UpdateSource  # noqa: E402
from web_monolith.ws.progress import EventBus, ProgressEvent  # noqa: E402

from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives import serialization  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers — minimal keypair so the signature bench is self-contained.
# ---------------------------------------------------------------------------


def _ed25519_keypair() -> tuple[bytes, Ed25519PublicKey]:
    """Return (private_pem_bytes, public_key) for Ed25519 sign/verify."""
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return pem, pub


def _ed25519_pub_pem(pub: Ed25519PublicKey) -> bytes:
    return pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


# ---------------------------------------------------------------------------
# Shared fixtures — isolated tmp-path backends so the bench suite never
# touches the real ``~/.novel-fusion`` tree.
# ---------------------------------------------------------------------------


@pytest.fixture
def l2_adapter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PersistentMemoryAdapter:
    """A persistent adapter rooted at ``tmp_path`` (not the user's home)."""
    monkeypatch.setattr(
        "web_monolith.adapters.memory_persistent.PROJECTS_ROOT",
        str(tmp_path / "projects"),
    )
    return PersistentMemoryAdapter()


@pytest.fixture
def l2_cache(l2_adapter: PersistentMemoryAdapter) -> MemoryCache:
    return MemoryCache(l2_adapter, ttl_s=60.0, max_entries=1024)


# ---------------------------------------------------------------------------
# 1. L2 memory benchmarks
# ---------------------------------------------------------------------------


def test_benchmark_l2_create_project(benchmark, l2_adapter: PersistentMemoryAdapter) -> None:
    """Single project creation: target < 50ms."""
    def _create() -> dict[str, Any]:
        # Use a unique name per iteration so the collision-avoidance
        # loop doesn't blow up; the function under test is the
        # directory-create + JSON-write path.
        return l2_adapter.create_project(name=f"bench-proj-{time.perf_counter_ns()}")
    result = benchmark(_create)
    assert result["id"]
    benchmark.extra_info["v22_target_ms"] = 50


def test_benchmark_l2_upsert_chapter(benchmark, l2_adapter: PersistentMemoryAdapter) -> None:
    """Single chapter upsert: target < 30ms (small JSON payload)."""
    proj = l2_adapter.create_project(name="bench-upsert")

    def _upsert() -> dict[str, Any]:
        return l2_adapter.upsert_chapter(proj["id"], {
            "chapter_id": f"ch_{time.perf_counter_ns()}",
            "title": "bench chapter",
            "body_md": "lorem ipsum " * 50,
            "state": "draft",
        })
    result = benchmark(_upsert)
    assert result["chapter_id"]
    benchmark.extra_info["v22_target_ms"] = 30


def test_benchmark_l2_persistent_roundtrip_100_chapters(
    benchmark, l2_adapter: PersistentMemoryAdapter,
) -> None:
    """100 chapters × (create + read + update + read).  Target < 5s."""
    proj = l2_adapter.create_project(name="bench-roundtrip-100")

    def _roundtrip() -> int:
        count = 0
        for i in range(100):
            ch = l2_adapter.upsert_chapter(proj["id"], {
                "chapter_id": f"ch_{i}",
                "title": f"chapter {i}",
                "body_md": f"body {i} " * 80,
                "state": "draft",
            })
            ch_id = ch["chapter_id"]
            # Read
            assert l2_adapter.get_chapter(proj["id"], ch_id) is not None
            # Update
            l2_adapter.upsert_chapter(proj["id"], {
                "chapter_id": ch_id,
                "title": f"chapter {i} revised",
                "body_md": f"body {i} revised " * 80,
                "state": "review",
            })
            assert l2_adapter.get_chapter(proj["id"], ch_id)["state"] == "review"
            count += 1
        return count
    result = benchmark(_roundtrip)
    assert result == 100
    benchmark.extra_info["v22_target_s"] = 5.0


# ---------------------------------------------------------------------------
# 2. WebSocket event bus benchmarks
# ---------------------------------------------------------------------------


def test_benchmark_ws_event_publish_to_redis(benchmark) -> None:
    """Single ProgressEvent.publish() latency on the in-memory bus."""
    bus = EventBus()

    async def _publish_one() -> int:
        delivered = 0
        # Single subscriber so the loop just walks the match table.
        q = await bus.subscribe("proj-bench", "ch-bench")
        await bus.publish(ProgressEvent(
            kind="commit", project_id="proj-bench", chapter_id="ch-bench",
            payload={"commit_id": "x"}, progress={"current": 1, "total": 1},
        ))
        # Drain the subscriber so the test is deterministic.
        ev = await q.get()
        delivered = 1 if ev is not None else 0
        await bus.unsubscribe("proj-bench", "ch-bench", q)
        return delivered

    delivered = benchmark(lambda: asyncio.run(_publish_one()))
    assert delivered == 1
    benchmark.extra_info["v22_target_ms"] = 5


def test_benchmark_ws_event_delivery_latency(benchmark) -> None:
    """End-to-end: publish → subscriber queue → recv (in-memory bus)."""
    bus = EventBus()

    async def _e2e() -> float:
        q = await bus.subscribe("proj-e2e", "ch-e2e")
        t0 = time.perf_counter()
        await bus.publish(ProgressEvent(
            kind="commit", project_id="proj-e2e", chapter_id="ch-e2e",
            payload={"commit_id": "y"}, progress={"current": 1, "total": 1},
        ))
        await q.get()
        elapsed = (time.perf_counter() - t0) * 1000.0
        await bus.unsubscribe("proj-e2e", "ch-e2e", q)
        return elapsed

    ms = benchmark(lambda: asyncio.run(_e2e()))
    benchmark.extra_info["v22_target_ms"] = 5
    benchmark.extra_info["observed_ms"] = ms


# ---------------------------------------------------------------------------
# 3. S3 update channel benchmarks
# ---------------------------------------------------------------------------


def test_benchmark_s3_manifest_signature_verify(benchmark, tmp_path: Path) -> None:
    """Ed25519 manifest verify against one trusted public key."""
    priv_pem, pub = _ed25519_keypair()
    pub_path = tmp_path / "trusted.pub"
    pub_path.write_bytes(_ed25519_pub_pem(pub))

    manifest = UpdateManifest(
        version="0.42.0", sha256="f" * 64,
        url="https://example.com/release.exe",
        release_notes="bench release",
    )
    sig = sign_manifest(manifest, priv_pem)

    def _verify() -> bool:
        return verify_manifest(manifest, sig, [pub_path])

    ok = benchmark(_verify)
    assert ok is True
    benchmark.extra_info["v22_target_ms"] = 1.0


def test_benchmark_s3_manifest_fetch_with_pool(benchmark, tmp_path: Path) -> None:
    """S3UpdateSource.fetch_manifest through the shared pool client.

    Uses httpx.MockTransport so the bench never touches AWS; the goal
    is to measure the pool-routing overhead, not the network.
    """
    import httpx
    priv_pem, pub = _ed25519_keypair()
    pub_path = tmp_path / "trusted.pub"
    pub_path.write_bytes(_ed25519_pub_pem(pub))

    cfg = UpdaterConfig(
        s3_endpoint_url="https://bench.example",
        s3_pool_size=10,
        manifest_public_keys=[pub_path],
    )
    manifest = UpdateManifest(
        version="0.43.0", sha256="a" * 64,
        url="https://bench.example/release.exe",
        release_notes="pool bench",
    )
    sig = sign_manifest(manifest, priv_pem)
    signed_payload = {
        "version": manifest.version, "sha256": manifest.sha256,
        "url": manifest.url, "release_notes": manifest.release_notes,
        "signature": sig, "public_keys": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=signed_payload)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(timeout=5.0, transport=transport)
    source = S3UpdateSource(cfg, client=client)
    try:
        def _fetch() -> Any:
            return source.fetch_manifest()
        result = benchmark(_fetch)
        assert result is not None and result.version == "0.43.0"
    finally:
        source.close()
    benchmark.extra_info["v22_target_ms"] = 10


# ---------------------------------------------------------------------------
# 4. Audit log benchmarks
# ---------------------------------------------------------------------------


def test_benchmark_audit_event_record_sqlite(benchmark, tmp_path: Path) -> None:
    """Single ``AuditStore.record()`` round-trip (WAL-mode SQLite)."""
    from web_monolith.audit.models import AuditAction, AuditEvent

    store = AuditStore(db_path=tmp_path / "bench-audit.db")
    i = {"n": 0}

    def _record() -> str:
        i["n"] += 1
        ev = AuditEvent(
            actor_id="bench-user",
            action=AuditAction.CHAPTER_COMMIT,
            project_id="bench-proj",
            target_id=f"ch_{i['n']}",
        )
        store.record(ev)
        return ev.id

    eid = benchmark(_record)
    assert eid
    benchmark.extra_info["v22_target_ms"] = 5


def test_benchmark_gdpr_forget_chain_redaction(benchmark, tmp_path: Path) -> None:
    """GDPR forget on 1_000 audit rows — target < 500ms."""
    from web_monolith.audit.models import AuditAction, AuditEvent

    store = AuditStore(db_path=tmp_path / "bench-gdpr-audit.db")
    target_user = "bench-victim"

    # Seed 1_000 rows for the target user.
    rows = [
        AuditEvent(
            actor_id=target_user, actor_email=f"{target_user}@example.com",
            action=AuditAction.CHAPTER_COMMIT, project_id="p",
            target_id=f"ch_{j}", ip_address="10.0.0.1",
        )
        for j in range(1000)
    ]
    store.record_many(rows)

    def _forget() -> int:
        return store.forget_user(target_user)

    n = benchmark(_forget)
    assert n == 1000
    benchmark.extra_info["v22_target_ms"] = 500


# ---------------------------------------------------------------------------
# 5. Headline benchmark — 10k chapter fixture
# ---------------------------------------------------------------------------


def test_benchmark_10k_chapter_load(
    benchmark, l2_cache: MemoryCache, l2_adapter: PersistentMemoryAdapter,
) -> None:
    """10_000 chapters × (create + read + update + persist gate) within 60s.

    This is the ADR-0022 §6.1 acceptance budget.  The cache is warm
    after the first pass; the second read of each chapter is a HIT
    (target hit ratio > 80%).
    """
    proj = l2_cache._adapter.create_project(name="bench-10k")

    def _load() -> dict[str, Any]:
        # First pass: create + read (cold cache; first read = MISS).
        for i in range(10_000):
            ch_id = f"ch_{i:05d}"
            l2_cache._adapter.upsert_chapter(proj["id"], {
                "chapter_id": ch_id,
                "title": f"chapter {i}",
                "body_md": f"body {i} " * 40,
                "state": "draft",
            })
        # Second pass: read (warm cache; HIT).
        for i in range(10_000):
            ch_id = f"ch_{i:05d}"
            l2_cache.get_chapter(proj["id"], ch_id)
        # Third pass: update + cache-invalidate + read (cold again).
        for i in range(10_000):
            ch_id = f"ch_{i:05d}"
            l2_cache._adapter.upsert_chapter(proj["id"], {
                "chapter_id": ch_id,
                "title": f"chapter {i} revised",
                "body_md": f"body {i} revised " * 40,
                "state": "review",
            })
            l2_cache.invalidate(proj["id"], ch_id)
            l2_cache.get_chapter(proj["id"], ch_id)
        return {
            "hits": l2_cache.hits,
            "misses": l2_cache.misses,
            "hit_ratio": l2_cache.hit_ratio,
        }

    stats = benchmark(_load)
    benchmark.extra_info["v22_target_s"] = 60.0
    benchmark.extra_info["cache_hit_ratio"] = stats["hit_ratio"]
    benchmark.extra_info["chapters_processed"] = 10_000
    # ADR-0022 §6.1 contract: hit ratio > 80% on the warm read pass.
    assert stats["hit_ratio"] > 0.80, (
        f"cache hit ratio {stats['hit_ratio']:.2%} below 80% target"
    )
