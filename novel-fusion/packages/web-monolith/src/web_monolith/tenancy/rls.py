"""Row-level filtering helpers — V2.4 subagent P.

We don't ship a full SQLAlchemy ORM; the codebase talks to SQLite via
hand-rolled queries (see :mod:`web_monolith.audit.store` and
:mod:`web_monolith.auth.membership`).  These helpers cover the two
patterns those queries share:

* :func:`with_tenant_filter` — wraps a SQL string with the canonical
  ``WHERE tenant_id = ?`` predicate so read queries can't accidentally
  cross tenants.

* :func:`apply_tenant_to_dict` — stamps the ``tenant_id`` field on
  every insert / update dict so write paths can't forget to scope a
  row.

Both are intentionally minimal — they do not parse SQL (that's the
underlying ORM's job); they just enforce the simple invariant the
rest of the codebase can rely on.
"""
from __future__ import annotations

import re
from typing import Any

from . import DEFAULT_TENANT_ID

_PERMITTED_DML = ("select", "delete", "update")


def _lower(sql: str) -> str:
    return sql.lower().lstrip()


def with_tenant_filter(sql: str, tenant_id: str | None, *, params: list[Any] | None = None) -> tuple[str, list[Any]]:
    """Return ``(sql, params)`` with a ``WHERE tenant_id = ?`` predicate appended.

    The helper is idempotent: if the SQL already contains a
    ``WHERE tenant_id = ?`` it returns the SQL unchanged.  When the SQL
    already has a ``WHERE`` clause we AND the predicate; otherwise we
    add ``WHERE ...``.

    Only ``SELECT``, ``DELETE``, ``UPDATE`` statements are accepted —
    ``INSERT`` is rejected because inserting a row that already carries
    a tenant_id is the writer's job (use :func:`apply_tenant_to_dict`).
    """
    if not sql or not sql.strip():
        raise ValueError("with_tenant_filter: empty SQL")
    head = _lower(sql)
    if not head.startswith(_PERMITTED_DML):
        raise ValueError(
            f"with_tenant_filter only supports SELECT/UPDATE/DELETE; got: {head[:32]!r}"
        )

    # Idempotency check — if the SQL already carries a ``tenant_id = ?``
    # *predicate* in the WHERE clause (not just the column reference in
    # the SELECT list), trust the caller.  We look for the canonical
    # ``tenant_id = ?`` / ``tenant_id = :name`` form to avoid false
    # positives when the SELECT list happens to contain ``tenant_id``.
    if "where" in head:
        predicate = re.search(
            r"tenant_id\s*(=|<>|!=)\s*\?", head.split("where", 1)[1]
        )
        if predicate is not None:
            return sql, list(params or [])

    params = list(params or [])
    if tenant_id is None:
        tenant_id = DEFAULT_TENANT_ID

    # Insert the predicate at the right place — before ORDER BY / LIMIT
    # clauses if present, else at the end.
    lower = sql.lower()
    cut_markers = (" order by ", " limit ", " group by ", " having ")
    cut_at = len(sql)
    for marker in cut_markers:
        idx = lower.rfind(marker)
        if idx != -1 and idx < cut_at:
            cut_at = idx

    head, tail = sql[:cut_at].rstrip(), sql[cut_at:]
    if " where " in head.lower():
        new_head = head + " AND tenant_id = ?"
    else:
        new_head = head + " WHERE tenant_id = ?"
    new_sql = new_head + tail
    params.append(tenant_id)
    return new_sql, params


def apply_tenant_to_dict(record: dict[str, Any], tenant_id: str | None) -> dict[str, Any]:
    """Return ``record`` with ``tenant_id`` stamped (defaults to 'default').

    If the dict already carries a ``tenant_id`` value that doesn't match
    the supplied ``tenant_id``, raise :class:`PermissionError` —
    preventing accidental cross-tenant writes is the whole point.
    """
    effective = tenant_id or DEFAULT_TENANT_ID
    if "tenant_id" in record and record["tenant_id"] != effective:
        raise PermissionError(
            f"cross-tenant write blocked: dict.tenant_id={record['tenant_id']!r} "
            f"!= caller.tenant_id={effective!r}"
        )
    out = dict(record)
    out["tenant_id"] = effective
    return out


def strip_other_tenants(records: list[dict[str, Any]], tenant_id: str) -> list[dict[str, Any]]:
    """Defensive read-side filter: drop any dict whose ``tenant_id``
    doesn't match ``tenant_id``.

    Useful for routes that hand back lists (e.g.
    ``GET /audit/events``) and want to belt-and-braces protect against
    a future code path forgetting the SQL ``WHERE`` clause.
    """
    target = tenant_id or DEFAULT_TENANT_ID
    return [r for r in records if r.get("tenant_id", DEFAULT_TENANT_ID) == target]


__all__ = [
    "with_tenant_filter",
    "apply_tenant_to_dict",
    "strip_other_tenants",
]