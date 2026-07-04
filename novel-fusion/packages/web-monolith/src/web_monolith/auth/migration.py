"""Local → IdP user migration helper (V2.3 task 2).

When an operator flips ``AUTH_PROVIDER`` from ``local`` to ``okta`` /
``auth0`` / ``azure_ad``, the existing local user base needs to be
re-homed into the IdP directory so their first login at the new
provider can be JIT-provisioned (or pre-provisioned via SCIM).

This module exposes :func:`import_from_local_csv` which reads a CSV
(one row per local user) and emits a normalised IdP-ready JSON
manifest under ``~/.novel-fusion/migration/<batch_id>.json``.  The
operator then feeds that manifest to the IdP's bulk-import tool
(Okta's "Import Users from CSV", Auth0's ``auth0 users import``,
or Azure AD's bulk-create Graph API).
"""
from __future__ import annotations

import csv
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import IdPConfig, map_group_to_role
from .models import Role

# Default output directory; operators can override by passing
# ``output_dir=...`` to :func:`import_from_local_csv`.
_DEFAULT_OUTPUT_DIR = Path.home() / ".novel-fusion" / "migration"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# Recognised CSV columns → IdP attribute mapping.  Operators can
# extend the recognised header set by passing ``extra_columns=...``
# to :func:`import_from_local_csv`.
DEFAULT_COLUMN_MAP: dict[str, str] = {
    "email": "email",
    "display_name": "displayName",
    "first_name": "firstName",
    "last_name": "lastName",
    "roles": "groups",
    "groups": "groups",
    "department": "department",
    "title": "title",
}


def _normalise_row(
    row: dict[str, str], *, provider: str, config: IdPConfig
) -> dict[str, Any]:
    """Translate a CSV row into a single IdP-ready user record.

    Groups are converted to the IdP-recognised name (the V2.3 group
    mapping is defined in :mod:`.config`); the operator only needs to
    add the groups to the IdP directory *once* — after that SCIM keeps
    them in sync.
    """
    email = (row.get("email") or "").strip().lower()
    if not email:
        raise ValueError("CSV row missing required 'email' column")
    display_name = (row.get("display_name") or "").strip() or email
    first_name = (row.get("first_name") or "").strip()
    last_name = (row.get("last_name") or "").strip()
    if not first_name and not last_name and " " in display_name:
        parts = display_name.split(" ", 1)
        first_name, last_name = parts[0], parts[1]

    raw_groups = (row.get("groups") or row.get("roles") or "").strip()
    if raw_groups:
        groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
    else:
        groups = []

    # Map local Role values to IdP group names so the JITProvisioner
    # can recover the same role on the new provider's first login.
    if "roles" in row and row["roles"]:
        local_roles = {r.strip() for r in row["roles"].split(",") if r.strip()}
        for r in local_roles:
            try:
                role = Role(r)
            except ValueError:
                continue
            group_name = _reverse_role_to_group(role.value)
            if group_name and group_name not in groups:
                groups.append(group_name)

    # Provider-specific extensions.
    extra: dict[str, Any] = {}
    if provider == "okta":
        extra["login"] = email
    elif provider == "auth0":
        extra["connection"] = "Username-Password-Authentication"
    elif provider == "azure_ad":
        extra["userPrincipalName"] = email
        extra["mailNickname"] = email.split("@", 1)[0]
        extra["accountEnabled"] = True
        extra["usageLocation"] = "US"

    return {
        "email": email,
        "displayName": display_name,
        "firstName": first_name,
        "lastName": last_name,
        "groups": groups,
        "department": (row.get("department") or "").strip(),
        "title": (row.get("title") or "").strip(),
        "provider": provider,
        "providerAttributes": extra,
    }


def _reverse_role_to_group(role_value: str) -> str | None:
    """Map a :class:`Role` value back to its canonical IdP group name."""
    for group, mapped in {
        "novel-fusion-admins": "ADMIN",
        "novel-fusion-editors": "EDITOR",
        "novel-fusion-reviewers": "REVIEWER",
        "novel-fusion-authors": "AUTHOR",
    }.items():
        if mapped == role_value:
            return group
    return None


def import_from_local_csv(
    csv_path: str | Path,
    *,
    provider: str,
    config: IdPConfig | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Bulk-import local users from a CSV into an IdP-ready manifest.

    Parameters
    ----------
    csv_path:
        Path to the source CSV.  Must include a header row with at
        least ``email`` + ``display_name`` (or ``first_name`` /
        ``last_name``).  Optional columns: ``groups`` / ``roles``,
        ``department``, ``title``.
    provider:
        Target IdP (``"okta"`` / ``"auth0"`` / ``"azure_ad"``).  The
        function only produces the *manifest* — the operator then
        feeds it to the IdP's bulk-import tool.
    config:
        Optional :class:`IdPConfig` override.  When ``None``,
        :meth:`IdPConfig.from_env` is used so the migration picks up
        the same IdP_ADMIN_GROUP the runtime uses.
    output_dir:
        Directory to write the manifest under (default
        ``~/.novel-fusion/migration/``).

    Returns
    -------
    A summary dict ``{"batch_id": ..., "user_count": ..., "manifest_path": ...}``.
    """
    if provider not in {"okta", "auth0", "azure_ad"}:
        raise ValueError(
            f"unsupported provider {provider!r} (expected okta/auth0/azure_ad)"
        )
    cfg = config or IdPConfig.from_env()

    src = Path(csv_path).expanduser()
    if not src.is_file():
        raise FileNotFoundError(f"CSV not found: {src}")

    out_dir = Path(output_dir).expanduser() if output_dir else _DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    batch_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + secrets.token_hex(4)
    )

    users: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    seen_emails: set[str] = set()
    with open(src, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row_index, row in enumerate(reader, start=1):
            try:
                user = _normalise_row(row, provider=provider, config=cfg)
            except ValueError as exc:
                errors.append({"row": str(row_index), "error": str(exc)})
                continue
            email = user["email"]
            if email in seen_emails:
                errors.append({"row": str(row_index), "error": f"duplicate email {email!r}"})
                continue
            seen_emails.add(email)
            users.append(user)

    manifest = {
        "batch_id": batch_id,
        "provider": provider,
        "generated_at": _utc_now_iso(),
        "admin_group": cfg.idp_admin_group,
        "user_count": len(users),
        "error_count": len(errors),
        "users": users,
        "errors": errors,
    }

    manifest_path = out_dir / f"{batch_id}.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=False)

    return {
        "batch_id": batch_id,
        "user_count": len(users),
        "error_count": len(errors),
        "manifest_path": str(manifest_path),
    }


__all__ = [
    "import_from_local_csv",
    "DEFAULT_COLUMN_MAP",
]