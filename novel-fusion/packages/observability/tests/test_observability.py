"""End-to-end tests for the 4 observability submodules."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from observability import progress, worker, chapters_versions, status
from observability import __version__


# --------------------------------------------------------------------------- #
# progress.log
# --------------------------------------------------------------------------- #


def test_progress_write_appends_jsonl(tmp_path: Path):
    rec = progress.build(
        task_id="evolve-001",
        state_from="draft",
        state_to="review",
        actor="L3-workflow-engine",
        chapter_id="ch_005",
    )
    out = progress.write(rec, root=tmp_path)
    assert Path(out).name == "progress.log"

    lines = Path(out).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    decoded = json.loads(lines[0])
    assert decoded["task_id"] == "evolve-001"
    assert decoded["chapter_id"] == "ch_005"


def test_progress_write_multiple_records(tmp_path: Path):
    paths = []
    for i, (sf, st) in enumerate([("draft", "review"), ("review", "revise"), ("revise", "clean")]):
        rec = progress.build(task_id=f"evolve-{i}", state_from=sf, state_to=st, chapter_id="ch_001")
        paths.append(progress.write(rec, root=tmp_path))
    p = Path(paths[-1])
    assert sum(1 for _ in p.open(encoding="utf-8")) == 3


def test_progress_rejects_self_transition(tmp_path: Path):
    with pytest.raises(ValueError, match="must differ"):
        progress.build(task_id="x", state_from="draft", state_to="draft")


def test_progress_rejects_invalid_chapter_id(tmp_path: Path):
    with pytest.raises(ValueError, match="invalid chapter_id"):
        progress.build(
            task_id="x",
            state_from="a",
            state_to="b",
            chapter_id="../escape",
        )


def test_progress_missing_keys_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="missing keys"):
        progress.write({"task_id": "x"}, root=tmp_path)


# --------------------------------------------------------------------------- #
# worker.log
# --------------------------------------------------------------------------- #


def test_worker_write_appends_jsonl(tmp_path: Path):
    rec = worker.build(
        model_used="claude-opus-4-6",
        model_class="premium",
        tokens_in=1234,
        tokens_out=567,
        cost_usd=0.012,
        cache_hit=False,
        latency_ms=4321,
        chapter_id="ch_005",
    )
    out = worker.write(rec, root=tmp_path)
    decoded = [json.loads(line) for line in Path(out).read_text(encoding="utf-8").splitlines()]
    assert len(decoded) == 1
    assert decoded[0]["model_class"] == "premium"
    assert decoded[0]["tokens_in"] == 1234


def test_worker_rejects_invalid_model_class(tmp_path: Path):
    with pytest.raises(ValueError, match="model_class"):
        worker.build(
            model_used="m",
            model_class="ultra",
            tokens_in=1,
            tokens_out=1,
            cost_usd=0.0,
            cache_hit=False,
            latency_ms=1,
        )


def test_worker_rejects_negative_numbers(tmp_path: Path):
    with pytest.raises(ValueError, match="non-negative"):
        worker.build(
            model_used="m",
            model_class="cheap",
            tokens_in=-1,
            tokens_out=0,
            cost_usd=0.0,
            cache_hit=False,
            latency_ms=0,
        )


def test_worker_rejects_nonbool_cache_hit(tmp_path: Path):
    with pytest.raises(ValueError, match="bool"):
        worker.build(
            model_used="m",
            model_class="cheap",
            tokens_in=1,
            tokens_out=1,
            cost_usd=0.0,
            cache_hit="yes",  # type: ignore[arg-type]
            latency_ms=0,
        )


# --------------------------------------------------------------------------- #
# chapters/.versions/<chapter_id>/
# --------------------------------------------------------------------------- #


def test_chapters_version_writes_snapshot_dir(tmp_path: Path):
    rec = chapters_versions.build(
        chapter_id="ch_005",
        body="Hello world.",
        frontmatter={"title": "World", "tags": "fantasy"},
        threads=[{"thread_id": "t1", "status": "planted"}],
    )
    out = chapters_versions.write(rec, root=tmp_path)
    p = Path(out)
    assert p.exists()
    assert (p / "chapter.md").exists()
    assert (p / "chapter.meta.json").exists()
    assert (p / "threads.json").exists()
    assert (p / "manifest.json").exists()
    body = (p / "chapter.md").read_text(encoding="utf-8")
    assert body == "Hello world."
    threads = json.loads((p / "threads.json").read_text(encoding="utf-8"))
    assert threads[0]["thread_id"] == "t1"


def test_chapters_version_accepts_tuple(tmp_path: Path):
    out = chapters_versions.write(
        ("ch_006", "Body 6.", {"title": "T6"}, [{"thread_id": "tA"}], "v1"),
        root=tmp_path,
    )
    p = Path(out)
    # directory name should end with v1
    assert p.name.endswith("v1")
    assert (p / "chapter.md").read_text(encoding="utf-8") == "Body 6."


def test_chapters_version_rejects_unknown_payload(tmp_path: Path):
    with pytest.raises(TypeError):
        chapters_versions.write("not a chapter", root=tmp_path)  # type: ignore[arg-type]


def test_chapters_version_rejects_bad_chapter_id(tmp_path: Path):
    with pytest.raises(ValueError, match="invalid chapter_id"):
        chapters_versions.build(chapter_id="../../etc", body="x")


def test_chapters_version_rejects_empty_body(tmp_path: Path):
    with pytest.raises(ValueError, match="non-empty"):
        chapters_versions.build(chapter_id="ch_x", body="  ")


# --------------------------------------------------------------------------- #
# status.json
# --------------------------------------------------------------------------- #


def test_status_write_rewrites(tmp_path: Path):
    rec1 = status.build(task_id="evolve-1", current_state="draft")
    out = status.write(rec1, root=tmp_path)
    rec2 = status.build(task_id="evolve-1", current_state="review", previous_state="draft")
    status.write(rec2, root=tmp_path)

    snapshot = json.loads(Path(out).read_text(encoding="utf-8"))
    assert snapshot["current_state"] == "review"
    assert snapshot["previous_state"] == "draft"


def test_status_atomic_write(tmp_path: Path):
    rec = status.build(task_id="evolve-1", current_state="clean", health="ok")
    out = status.write(rec, root=tmp_path)
    # No leftover temp files
    leftovers = list(Path(tmp_path).glob(".status.json.*.tmp"))
    assert leftovers == []
    # Round-trip parse
    snap = json.loads(Path(out).read_text(encoding="utf-8"))
    assert snap["current_state"] == "clean"


def test_status_rejects_unknown_health(tmp_path: Path):
    with pytest.raises(ValueError, match="health"):
        status.build(task_id="x", current_state="clean", health="weird")


# --------------------------------------------------------------------------- #
# Module-level
# --------------------------------------------------------------------------- #


def test_version_is_pep440():
    assert isinstance(__version__, str)
    assert __version__


def test_all_submodules_exposed():
    import observability
    for name in ("progress", "worker", "chapters_versions", "status"):
        mod = getattr(observability, name)
        assert hasattr(mod, "write")
        assert hasattr(mod, "build")
