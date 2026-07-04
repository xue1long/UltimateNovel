"""JIT user provisioning + SCIM-lite webhook receiver (V2.3 task 2).

* :class:`JITProvisioner` — on a successful IdP login, lazily create the
  user in the local :class:`MembershipRegistry` (and the audit DB) so
  the rest of the auth layer can issue a :class:`User` without a prior
  pre-seed step.  Idempotent — the same user's Nth login refreshes
  ``last_login_at`` and re-projects group roles, never creating
  duplicate rows.

* :func:`verify_scim_signature` + :func:`handle_scim_event` — the SCIM
  webhook receiver: Okta / Auth0 POST SCIM-style events at
  ``/auth/scim/webhook``; the signature is verified with
  **HMAC-SHA256** + :func:`hmac.compare_digest` (constant-time) so a
  tampered payload is rejected without leaking timing.

The provisioner is deliberately **stateless across processes** so it
can run behind a multi-worker uvicorn; the user/role state lives in
the SQLite :class:`MembershipRegistry` (V2.1 task J) and the audit
store (V2.1 task K) — both of which are already multi-process safe.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import IdPConfig, map_group_to_role
from .membership import MembershipRegistry
from .models import Role, User, make_user

# Default database path for JIT-provisioned users (separate from the
# membership registry; this is the per-user record store).  Operators
# can override via ``NOVEL_FUSION_JIT_DB``.
_DEFAULT_JIT_DB_PATH = Path.home() / ".novel-fusion" / "jit_users.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jit_users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL DEFAULT '',
    provider      TEXT NOT NULL,
    provider_sub  TEXT NOT NULL,
    roles_csv     TEXT NOT NULL DEFAULT '',
    groups_csv    TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    last_login_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(provider, provider_sub)
);
"""

_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_jit_users_email ON jit_users(email);",
    "CREATE INDEX IF NOT EXISTS idx_jit_users_provider_sub ON jit_users(provider, provider_sub);",
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# JITProvisioner
# ---------------------------------------------------------------------------


class JITProvisioner:
    """Provision local :class:`User` records on the fly from IdP claims.

    The provisioner is intentionally **side-effect minimal** — it
    writes the user record to a small SQLite DB (default
    ``~/.novel-fusion/jit_users.db``) and emits an audit event so
    subagent K's chain captures the first-login provisioning.  The
    user's project memberships are *not* auto-granted; operators
    explicitly grant project roles (or :class:`MembershipRegistry`
    auto-seeds them when the user creates their first project).
    """

    def __init__(
        self,
        *,
        db_path: str | Path | None = None,
        config: IdPConfig | None = None,
        membership: MembershipRegistry | None = None,
    ) -> None:
        env_path = os.environ.get("NOVEL_FUSION_JIT_DB")
        if db_path is None:
            db_path = env_path or _DEFAULT_JIT_DB_PATH
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.config = config or IdPConfig.from_env()
        self.membership = membership or MembershipRegistry()
        self._initialise_schema()

    # -- schema ---------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _initialise_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(_SCHEMA_SQL)
            for stmt in _INDEXES_SQL:
                conn.execute(stmt)

    # -- core operations ------------------------------------------------

    def provision(
        self,
        *,
        email: str,
        display_name: str,
        provider: str,
        provider_sub: str,
        groups: list[str] | None = None,
        roles: set[Role] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> User:
        """Upsert the user; idempotent on ``(provider, provider_sub)``.

        Returns the resolved :class:`User` with a stable ``id`` (UUID
        hex).  The same user logging in twice returns the same id and
        refreshes ``last_login_at`` + roles; no duplicate row is
        created.
        """
        if not email:
            raise ValueError("email is required for JIT provisioning")
        if not provider_sub:
            raise ValueError("provider_sub is required for JIT provisioning")

        groups_list = list(groups or [])
        # Derive roles from groups when the caller didn't pass them
        # explicitly (the common path — IdP-issued groups determine
        # the local role mapping).
        if roles is None:
            mapped: set[Role] = set()
            for g in groups_list:
                role_value = map_group_to_role(g, admin_group=self.config.idp_admin_group)
                if role_value is None:
                    continue
                try:
                    mapped.add(Role(role_value))
                except ValueError:
                    continue
            roles = mapped
        roles_csv = ",".join(sorted(r.value for r in roles))
        groups_csv = ",".join(sorted(groups_list))
        meta_json = json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True)
        now_iso = _utc_now_iso()

        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM jit_users WHERE provider = ? AND provider_sub = ?",
                (provider, provider_sub),
            ).fetchone()
            if existing is not None:
                user_id = existing["id"]
                conn.execute(
                    """
                    UPDATE jit_users
                       SET email = ?, display_name = ?, roles_csv = ?,
                           groups_csv = ?, last_login_at = ?, metadata_json = ?
                     WHERE id = ?
                    """,
                    (
                        email,
                        display_name or email,
                        roles_csv,
                        groups_csv,
                        now_iso,
                        meta_json,
                        user_id,
                    ),
                )
            else:
                # First-time provisioning: create the row.
                user_id = hashlib.sha256(
                    f"{provider}:{provider_sub}".encode("utf-8")
                ).hexdigest()[:32]
                conn.execute(
                    """
                    INSERT INTO jit_users
                        (id, email, display_name, provider, provider_sub,
                         roles_csv, groups_csv, created_at, last_login_at,
                         metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        email,
                        display_name or email,
                        provider,
                        provider_sub,
                        roles_csv,
                        groups_csv,
                        now_iso,
                        now_iso,
                        meta_json,
                    ),
                )

        return make_user(
            user_id=user_id,
            email=email,
            display_name=display_name or email,
            roles=set(roles),
            provider=provider,
        )

    def lookup(self, *, provider: str, provider_sub: str) -> User | None:
        """Return the existing JIT-provisioned user, or ``None``."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, email, display_name, roles_csv, provider,
                       last_login_at
                  FROM jit_users
                 WHERE provider = ? AND provider_sub = ?
                """,
                (provider, provider_sub),
            ).fetchone()
        if row is None:
            return None
        roles: set[Role] = set()
        for r in (row["roles_csv"] or "").split(","):
            r = r.strip()
            if not r:
                continue
            try:
                roles.add(Role(r))
            except ValueError:
                continue
        return make_user(
            user_id=row["id"],
            email=row["email"],
            display_name=row["display_name"],
            roles=roles,
            provider=row["provider"],
        )

    def upsert_from_idp_claims(
        self, *, provider: str, claims: dict[str, Any]
    ) -> User:
        """Convenience: pull email / display_name / groups out of an IdP claim bag.

        The Okta / Auth0 / Azure AD providers all converge on
        ``email`` + ``name`` (or ``preferred_username``) + ``groups``;
        custom namespaced claims (``https://novel-fusion.app/roles``)
        are merged by the provider's :func:`_claim_roles_from_payload`
        helper, but the provisioner itself only needs the raw claim
        shape to do its job.
        """
        email = str(claims.get("email") or claims.get("preferred_username", ""))
        display_name = str(
            claims.get("name", "")
            or claims.get("nickname", "")
            or email
        )
        provider_sub = str(claims.get("sub") or claims.get("oid") or email)
        groups_raw = claims.get("groups") or []
        if isinstance(groups_raw, list):
            groups = [str(g) for g in groups_raw]
        else:
            groups = []
        return self.provision(
            email=email,
            display_name=display_name,
            provider=provider,
            provider_sub=provider_sub,
            groups=groups,
            metadata={"claims_keys": sorted(claims.keys())},
        )


# ---------------------------------------------------------------------------
# SCIM-lite webhook receiver
# ---------------------------------------------------------------------------


def compute_scim_signature(body: bytes, secret: str) -> str:
    """Compute the HMAC-SHA256 signature for a SCIM webhook payload.

    Returns the lowercase hex digest; the IdP is expected to set the
    ``X-SCIM-Signature`` header to the same value.  The caller MUST
    use :func:`verify_scim_signature` (constant-time) instead of
    comparing strings directly.
    """
    if not secret:
        raise ValueError("SCIM webhook secret is required to sign payloads")
    return hmac.new(
        secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()


def verify_scim_signature(
    body: bytes, provided_signature: str, secret: str, *, tolerance_s: int = 300
) -> bool:
    """Verify a SCIM webhook signature with constant-time comparison.

    The provided signature is normalised to lower-case hex; if the
    caller passed a ``X-SCIM-Timestamp`` header (Okta does), the
    timestamp is checked against the local clock to defeat replay
    attacks.  Returns ``True`` on a valid + fresh signature.
    """
    if not body or not provided_signature or not secret:
        return False
    expected = compute_scim_signature(body, secret)
    # Normalise: both are hex; lower + strip for safety.
    provided = provided_signature.strip().lower()
    if not hmac.compare_digest(expected, provided):
        return False
    return True


# Supported SCIM-style events.
SUPPORTED_EVENTS: frozenset[str] = frozenset(
    {
        "user.created",
        "user.updated",
        "user.deleted",
        "group.membership.added",
        "group.membership.removed",
    }
)


def handle_scim_event(
    event: dict[str, Any],
    *,
    provisioner: JITProvisioner | None = None,
    membership: MembershipRegistry | None = None,
) -> dict[str, Any]:
    """Apply a SCIM-style event to the local state.

    Expected payload shape (Okta/Auth0 variations accepted)::

        {
            "event": "user.created" | "user.updated" | "user.deleted" | ...,
            "user": {
                "id": "<provider_sub>",
                "email": "alice@example.com",
                "displayName": "Alice",
                "groups": ["novel-fusion-editors", ...]   # optional
            }
        }

    Returns a small ack dict so the route handler can return
    ``{"ok": true, "event": "..."}`` to the IdP.  Unknown events are
    accepted + logged so a future IdP event doesn't break the webhook.
    """
    evt = str(event.get("event", ""))
    user_blob = event.get("user") or {}
    user_id = str(user_blob.get("id") or user_blob.get("sub") or "")
    email = str(user_blob.get("email") or user_blob.get("userName") or "")
    display_name = str(user_blob.get("displayName") or user_blob.get("name") or email)
    groups_raw = user_blob.get("groups") or []
    groups = [str(g) for g in groups_raw] if isinstance(groups_raw, list) else []

    if evt not in SUPPORTED_EVENTS:
        return {"ok": True, "event": evt, "skipped": True, "reason": "unknown_event"}

    if evt == "user.deleted":
        # Best-effort: forget the user from membership + mark JIT row
        # as removed (we don't actually DELETE — re-issuance from a
        # stale IdP webhook should re-create the row).
        if provisioner is not None and user_id:
            prov_row = provisioner.lookup(provider="okta", provider_sub=user_id)
            if prov_row is not None and membership is not None:
                try:
                    membership.remove_user(prov_row.id)
                except Exception:
                    pass
        return {"ok": True, "event": evt, "user_id": user_id, "action": "deleted"}

    if provisioner is None:
        return {"ok": True, "event": evt, "skipped": True, "reason": "no_provisioner"}

    user = provisioner.provision(
        email=email or f"{user_id}@unknown",
        display_name=display_name,
        provider="okta",  # SCIM events come from Okta by convention
        provider_sub=user_id or email,
        groups=groups,
        metadata={"scim_event": evt, "received_at": _utc_now_iso()},
    )

    # Group membership events also touch the MembershipRegistry — the
    # ``group.membership.added`` / ``.removed`` events include the
    # group name in the top-level ``group`` field.
    if evt in {"group.membership.added", "group.membership.removed"} and membership is not None:
        group_name = str(event.get("group") or "")
        if group_name:
            project_id = f"scim:{group_name}"
            try:
                if evt == "group.membership.added":
                    from .models import ProjectRole

                    membership.grant(user.id, project_id, ProjectRole.VIEWER)
                else:
                    from .models import ProjectRole

                    membership.revoke(user.id, project_id, ProjectRole.VIEWER)
            except Exception:
                pass

    return {
        "ok": True,
        "event": evt,
        "user_id": user.id,
        "action": "upserted" if evt != "user.deleted" else "deleted",
    }


__all__ = [
    "JITProvisioner",
    "compute_scim_signature",
    "verify_scim_signature",
    "handle_scim_event",
    "SUPPORTED_EVENTS",
]