"""V2.1-J membership registry tests — grant / revoke / list_user_projects / GDPR forget."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from web_monolith.auth.membership import MembershipRegistry
from web_monolith.auth.models import ProjectRole


@pytest.fixture
def registry(tmp_path: Path) -> MembershipRegistry:
    """A fresh per-test registry anchored at a tmp SQLite file."""
    os.environ["NOVEL_FUSION_MEMBERSHIP_DB"] = str(tmp_path / "m.db")
    return MembershipRegistry()


# ---------------------------------------------------------------------------
# grant / revoke
# ---------------------------------------------------------------------------


def test_grant_and_revoke(registry: MembershipRegistry) -> None:
    """grant() persists; revoke() drops the row."""
    registry.grant("alice", "p1", ProjectRole.OWNER)
    roles = registry.list_user_roles("alice", "p1")
    assert roles == {ProjectRole.OWNER}
    # Idempotent grant — same role → no error.
    registry.grant("alice", "p1", ProjectRole.OWNER)
    assert registry.list_user_roles("alice", "p1") == {ProjectRole.OWNER}
    # Revoke the role.
    removed = registry.revoke("alice", "p1", ProjectRole.OWNER)
    assert removed == 1
    assert registry.list_user_roles("alice", "p1") == set()


def test_grant_rejects_invalid_role(registry: MembershipRegistry) -> None:
    """grant() raises ValueError on an unknown role string."""
    with pytest.raises(ValueError):
        registry.grant("alice", "p1", "GOD_MODE")


def test_list_user_projects(registry: MembershipRegistry) -> None:
    """list_user_projects returns every project the user holds any role on."""
    registry.grant("bob", "alpha", ProjectRole.OWNER)
    registry.grant("bob", "beta", ProjectRole.CONTRIBUTOR)
    registry.grant("carol", "alpha", ProjectRole.VIEWER)
    assert registry.list_user_projects("bob") == {"alpha", "beta"}
    assert registry.list_user_projects("carol") == {"alpha"}
    assert registry.list_user_projects("nobody") == set()


def test_remove_user_returns_dropped_projects(registry: MembershipRegistry) -> None:
    """remove_user drops every role for the user and returns the project ids."""
    registry.grant("eve", "p1", ProjectRole.OWNER)
    registry.grant("eve", "p2", ProjectRole.CONTRIBUTOR)
    registry.grant("eve", "p2", ProjectRole.VIEWER)
    removed = registry.remove_user("eve")
    assert sorted(removed) == ["p1", "p2"]
    assert registry.list_user_projects("eve") == set()


def test_list_project_members(registry: MembershipRegistry) -> None:
    """list_project_members returns the user → role set mapping for a project."""
    registry.grant("alice", "p1", ProjectRole.OWNER)
    registry.grant("alice", "p1", ProjectRole.VIEWER)
    registry.grant("bob", "p1", ProjectRole.CONTRIBUTOR)
    members = registry.list_project_members("p1")
    assert members == {
        "alice": {ProjectRole.OWNER, ProjectRole.VIEWER},
        "bob": {ProjectRole.CONTRIBUTOR},
    }


def test_revoke_all_roles(registry: MembershipRegistry) -> None:
    """revoke() without a role argument drops every role on the project."""
    registry.grant("alice", "p1", ProjectRole.OWNER)
    registry.grant("alice", "p1", ProjectRole.VIEWER)
    removed = registry.revoke("alice", "p1")
    assert removed == 2
    assert registry.list_user_roles("alice", "p1") == set()


def test_membership_persists_across_instances(tmp_path: Path) -> None:
    """A second MembershipRegistry anchored at the same DB sees prior grants."""
    db = tmp_path / "shared.db"
    os.environ["NOVEL_FUSION_MEMBERSHIP_DB"] = str(db)
    r1 = MembershipRegistry()
    r1.grant("alice", "p1", ProjectRole.OWNER)
    r2 = MembershipRegistry()
    assert r2.list_user_roles("alice", "p1") == {ProjectRole.OWNER}