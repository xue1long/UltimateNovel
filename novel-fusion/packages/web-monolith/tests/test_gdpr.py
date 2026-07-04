"""GDPR endpoint tests (V2.1 task K).

The tests use the X-User-Id / X-User-Roles headers as the canonical
auth surface (matching what the V2.1-J OIDC middleware will set).
"""
from __future__ import annotations

import pytest

from web_monolith.audit.models import AuditAction


def _admin_headers(user_id: str = "admin-1") -> dict[str, str]:
    return {"X-User-Id": user_id, "X-User-Roles": "ADMIN"}


def test_export_returns_user_audit_trail(isolated_audit_db) -> None:
    """GET /gdpr/export/{user_id} returns audit events + memberships."""
    _app, client, emitter = isolated_audit_db
    # Seed two audit events for the target user via the live emitter.
    emitter.on_login(actor_id="alice", actor_email="alice@example.com", ip_address="1.2.3.4")
    emitter.on_chapter_commit(
        actor_id="alice", project_id="p1", chapter_id="c1", commit_id="commit-x",
    )

    resp = client.get("/gdpr/export/alice", headers=_admin_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_id"] == "alice"
    assert body["audit_event_count"] >= 2
    actions = {e["action"] for e in body["audit_events"]}
    assert "LOGIN" in actions
    assert "CHAPTER_COMMIT" in actions


def test_forget_redacts_actor_email_preserves_event_chain(isolated_audit_db) -> None:
    """POST /gdpr/forget redacts PII but keeps id+ts+actor_id intact."""
    _app, client, emitter = isolated_audit_db
    # Seed two events for alice + one for bob (must NOT be touched).
    emitter.on_login(actor_id="alice", actor_email="alice@example.com", ip_address="1.2.3.4")
    emitter.on_chapter_commit(actor_id="alice", project_id="p1", chapter_id="c1")
    emitter.on_login(actor_id="bob", actor_email="bob@example.com", ip_address="9.9.9.9")

    alice_event_ids_before = {e.id for e in emitter.store.list_for_user("alice")}
    alice_timestamps_before = {e.ts for e in emitter.store.list_for_user("alice")}
    assert len(alice_event_ids_before) == 2

    resp = client.post("/gdpr/forget/alice", headers=_admin_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert body["audit_events_redacted"] == 2
    assert body["user_id"] == "alice"

    # Chain integrity — every event id + ts is preserved.
    rows_after = emitter.store.list_for_user("alice")
    alice_event_ids_after = {e.id for e in rows_after}
    alice_timestamps_after = {e.ts for e in rows_after}
    assert alice_event_ids_after == alice_event_ids_before
    assert alice_timestamps_after == alice_timestamps_before
    # PII is redacted.
    assert all(e.actor_email == "[REDACTED]" for e in rows_after)
    assert all(e.ip_address == "" for e in rows_after)
    assert all(e.actor_id == "alice" for e in rows_after)
    # Bob's row is untouched.
    bob_rows = emitter.store.list_for_user("bob")
    assert len(bob_rows) == 1
    assert bob_rows[0].actor_email == "bob@example.com"


def test_forget_removes_project_memberships(isolated_audit_db) -> None:
    """POST /gdpr/forget drops the user from every project membership."""
    _app, client, emitter = isolated_audit_db
    # Create a project — the route auto-adds the caller as a member.
    # V2.1-J — POST /projects requires AUTHOR (or higher); EDITOR counts.
    project_resp = client.post(
        "/projects",
        json={"name": "ForgetMe", "description": ""},
        headers={"X-User-Id": "alice", "X-User-Roles": "AUTHOR"},
    )
    assert project_resp.status_code == 201
    project_id = project_resp.json()["id"]

    assert emitter.membership.list_for_user("alice") == [project_id]

    resp = client.post("/gdpr/forget/alice", headers=_admin_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert project_id in body["project_memberships_removed"]
    assert emitter.membership.list_for_user("alice") == []


def test_forget_requires_admin_role(isolated_audit_db) -> None:
    """A non-admin caller gets 403 + an RBAC_DENY audit event."""
    _app, client, emitter = isolated_audit_db
    resp = client.post(
        "/gdpr/forget/alice",
        headers={"X-User-Id": "bob", "X-User-Roles": "EDITOR"},
    )
    assert resp.status_code == 403
    rows = emitter.store.list_for_user("bob")
    deny_events = [r for r in rows if r.action == AuditAction.RBAC_DENY]
    assert len(deny_events) == 1
    assert deny_events[0].payload.get("required_role") == "ADMIN"


def test_audit_count_transparency_endpoint(isolated_audit_db) -> None:
    """GET /gdpr/audit/{user_id} returns count without leaking events."""
    _app, client, emitter = isolated_audit_db
    emitter.on_login(actor_id="alice", actor_email="alice@example.com")
    emitter.on_login(actor_id="alice", actor_email="alice@example.com")
    emitter.on_login(actor_id="alice", actor_email="alice@example.com")
    resp = client.get("/gdpr/audit/alice", headers=_admin_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_id"] == "alice"
    assert body["audit_event_count"] == 3


def test_export_self_allowed_for_non_admin(isolated_audit_db) -> None:
    """A non-admin user can export their own data; 403 for someone else's."""
    _app, client, emitter = isolated_audit_db
    emitter.on_login(actor_id="alice", actor_email="alice@example.com")

    # Self-export — allowed.
    resp = client.get(
        "/gdpr/export/alice",
        headers={"X-User-Id": "alice", "X-User-Roles": "EDITOR"},
    )
    assert resp.status_code == 200

    # Someone else's data — denied.
    resp2 = client.get(
        "/gdpr/export/bob",
        headers={"X-User-Id": "alice", "X-User-Roles": "EDITOR"},
    )
    assert resp2.status_code == 403