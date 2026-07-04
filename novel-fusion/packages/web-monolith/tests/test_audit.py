"""Audit log unit + integration tests (V2.1 task K).

Unit tests use a fresh ``AuditStore`` under ``tmp_path``; integration
tests use the ``isolated_audit_db`` fixture which wires the FastAPI
app to the same per-test store.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from web_monolith.audit.models import AuditAction, AuditEvent
from web_monolith.audit.store import AuditStore


@pytest.fixture
def store(tmp_path: Path) -> AuditStore:
    """Fresh AuditStore per test — never touches ~/.novel-fusion/audit.db."""
    return AuditStore(db_path=tmp_path / "audit.db")


# -- store-level tests ------------------------------------------------------


def test_audit_event_recorded(store: AuditStore) -> None:
    """A record() call lands in the SQLite store with all fields intact."""
    event = AuditEvent(
        actor_id="user-1",
        actor_email="u1@example.com",
        action=AuditAction.LOGIN,
        ip_address="10.0.0.1",
        user_agent="pytest/1.0",
    )
    store.record(event)
    rows = store.list_for_user("user-1")
    assert len(rows) == 1
    fetched = rows[0]
    assert fetched.id == event.id
    assert fetched.ts == event.ts
    assert fetched.action == AuditAction.LOGIN
    assert fetched.actor_email == "u1@example.com"
    assert fetched.ip_address == "10.0.0.1"


def test_audit_query_by_project(store: AuditStore) -> None:
    """query() filters by project_id."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    store.record_many(
        [
            AuditEvent(action=AuditAction.CHAPTER_COMMIT, project_id="alpha", actor_id="u"),
            AuditEvent(action=AuditAction.CHAPTER_COMMIT, project_id="beta", actor_id="u"),
            AuditEvent(action=AuditAction.CHAPTER_COMMIT, project_id="alpha", actor_id="u"),
        ]
    )
    rows = store.query(
        project_id="alpha",
        since=now - timedelta(hours=1),
        until=now + timedelta(hours=1),
    )
    assert {r.project_id for r in rows} == {"alpha"}
    assert len(rows) == 2


def test_audit_query_by_actor(store: AuditStore) -> None:
    """query() filters by actor_id when supplied."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    store.record_many(
        [
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="alice"),
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="bob"),
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="alice"),
        ]
    )
    rows = store.query(
        project_id="p",
        since=now - timedelta(hours=1),
        until=now + timedelta(hours=1),
        actor_id="alice",
    )
    assert len(rows) == 2
    assert {r.actor_id for r in rows} == {"alice"}


def test_audit_query_by_action(store: AuditStore) -> None:
    """query() filters by action enum when supplied."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    store.record_many(
        [
            AuditEvent(action=AuditAction.CHAPTER_COMMIT, project_id="p", actor_id="u"),
            AuditEvent(action=AuditAction.QUALITY_REVIEW, project_id="p", actor_id="u"),
            AuditEvent(action=AuditAction.CHAPTER_COMMIT, project_id="p", actor_id="u"),
        ]
    )
    rows = store.query(
        project_id="p",
        since=now - timedelta(hours=1),
        until=now + timedelta(hours=1),
        action=AuditAction.CHAPTER_COMMIT,
    )
    assert len(rows) == 2
    assert {r.action for r in rows} == {AuditAction.CHAPTER_COMMIT}


def test_audit_query_by_date_range(store: AuditStore) -> None:
    """query() honours the since / until bounds lexically on the ISO ts."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    store.record_many(
        [
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="u"),
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="u"),
            AuditEvent(action=AuditAction.LOGIN, project_id="p", actor_id="u"),
        ]
    )
    rows = store.query(
        project_id="p",
        since=now - timedelta(hours=1),
        until=now + timedelta(hours=1),
    )
    assert len(rows) == 3
    # Tightening `until` to the past excludes every row.
    rows_old = store.query(
        project_id="p",
        since=now - timedelta(days=2),
        until=now - timedelta(days=1),
    )
    assert rows_old == []


# -- emitter + route-level tests -------------------------------------------


def test_audit_emits_on_chapter_commit(isolated_audit_db) -> None:
    """POST /chapters/{id}/commit records a CHAPTER_COMMIT audit row."""
    _app, client, emitter = isolated_audit_db
    # V2.1-J — POST /projects requires AUTHOR (or higher).
    project_resp = client.post(
        "/projects",
        json={"name": "AuditNovel", "description": "x"},
        headers={"X-User-Id": "alice", "X-User-Roles": "AUTHOR"},
    )
    assert project_resp.status_code == 201
    project_id = project_resp.json()["id"]

    chapter_resp = client.post(
        "/chapters",
        json={
            "project_id": project_id,
            "chapter_id": "ch1",
            "title": "Chapter 1",
            "body_md": "hello world",
        },
        headers={"X-User-Id": "alice", "X-User-Roles": "EDITOR"},
    )
    assert chapter_resp.status_code == 201

    # V2.1-J — POST /chapters/{id}/commit requires project CONTRIBUTOR.
    # Grant alice CONTRIBUTOR on this project via the SQLite-backed
    # registry so the project-role dep passes.
    from web_monolith.auth.membership import MembershipRegistry
    from web_monolith.auth.models import ProjectRole

    _app.state.membership.grant("alice", project_id, ProjectRole.CONTRIBUTOR)

    commit_resp = client.post(
        "/chapters/ch1/commit",
        json={
            "project_id": project_id,
            "chapter_id": "ch1",
            "body_md": "final body",
        },
        headers={"X-User-Id": "alice", "X-User-Roles": "EDITOR"},
    )
    assert commit_resp.status_code == 200

    rows = emitter.store.list_for_user("alice")
    actions = [r.action for r in rows]
    assert AuditAction.PROJECT_CREATE in actions
    assert AuditAction.CHAPTER_COMMIT in actions
    commit_events = [r for r in rows if r.action == AuditAction.CHAPTER_COMMIT]
    assert commit_events[0].target_id == "ch1"
    assert commit_events[0].project_id == project_id


def test_audit_emits_on_rbac_deny(isolated_audit_db) -> None:
    """A non-admin caller hitting /gdpr/forget is denied + audited."""
    _app, client, emitter = isolated_audit_db
    resp = client.post(
        "/gdpr/forget/user-x",
        headers={"X-User-Id": "alice", "X-User-Roles": "EDITOR"},
    )
    assert resp.status_code == 403

    rows = emitter.store.list_for_user("alice")
    rbac_denies = [r for r in rows if r.action == AuditAction.RBAC_DENY]
    assert len(rbac_denies) == 1
    assert rbac_denies[0].payload.get("required_role") == "ADMIN"
    assert rbac_denies[0].target_id == "user-x"


def test_audit_emits_on_quota_exceeded_via_emitter(store: AuditStore) -> None:
    """Quota events use the QUOTA_EXCEEDED action and carry the quota name."""
    from web_monolith.audit.emitter import AuditEmitter

    emitter = AuditEmitter(store=store)
    emitter.on_quota_exceeded(
        actor_id="alice",
        quota="chapters_per_month",
        project_id="proj-42",
    )
    rows = store.list_for_user("alice")
    quota_events = [r for r in rows if r.action == AuditAction.QUOTA_EXCEEDED]
    assert len(quota_events) == 1
    assert quota_events[0].payload.get("quota") == "chapters_per_month"
    assert quota_events[0].project_id == "proj-42"