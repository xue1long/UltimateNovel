"""Lightweight project-membership registry (V2.1 task K).

The L2 memory adapter persists per-project state but does not (yet)
own a user-membership table; this module fills that gap so the GDPR
forget endpoint can drop a user from the projects they belong to
without depending on the V2.1-J auth subsystem's user table.

* In-memory only — process-local.
* Thread-safe.
* Membership is ``dict[user_id, set[project_id]]``; lookup is O(1).
"""
from __future__ import annotations

import threading
from typing import Iterable


class MembershipRegistry:
    """Track ``user_id -> set[project_id]`` for the GDPR forget path."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._members: dict[str, set[str]] = {}

    def add(self, user_id: str, project_id: str) -> None:
        with self._lock:
            self._members.setdefault(user_id, set()).add(project_id)

    def add_many(self, user_id: str, project_ids: Iterable[str]) -> None:
        with self._lock:
            bucket = self._members.setdefault(user_id, set())
            bucket.update(project_ids)

    def list_for_user(self, user_id: str) -> list[str]:
        with self._lock:
            return sorted(self._members.get(user_id, set()))

    def remove_user(self, user_id: str) -> list[str]:
        """Drop ``user_id`` entirely; return the projects they used to belong to."""
        with self._lock:
            return sorted(self._members.pop(user_id, set()))

    def remove_from_project(self, user_id: str, project_id: str) -> bool:
        with self._lock:
            bucket = self._members.get(user_id)
            if bucket is None or project_id not in bucket:
                return False
            bucket.discard(project_id)
            if not bucket:
                self._members.pop(user_id, None)
            return True


__all__ = ["MembershipRegistry"]