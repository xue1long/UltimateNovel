"""V2.7 subagent W — shared in-memory asyncpg stand-in.

Exposes the same protocol the V2.6 test fixtures use so the chaos
harness can wire ``PostgresChaos`` against the V2.6 storage helpers
without duplicating the stub class.  Re-importable from any test
that needs a connection-like object.
"""
from __future__ import annotations

import threading


class _StubResult:
    """Minimal fetchall-bearing result wrapper."""

    def __init__(self, rows: list | None = None) -> None:
        self._rows = list(rows or [])

    def fetchall(self) -> list:
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _StubAsyncpgConnection:
    """In-memory asyncpg stand-in used by the V2.6 storage suite + V2.7 chaos harness.

    Holds rows in a dict keyed by table; GUC state is keyed by
    ``threading.get_ident()`` so concurrent ``with_tenant_session``
    blocks on different threads get their own view — mirroring the
    per-connection ``SET LOCAL`` semantics in real PostgreSQL.

    This stub is the V2.7 canonical stub; the V2.6 test fixture
    (``tests/test_postgres_storage.py::_StubAsyncpgConnection``) is
    left in place for backwards compatibility — both stubs share the
    same protocol.
    """

    def __init__(self) -> None:
        self._rows: dict[str, list[dict]] = {}
        self._gucs_by_thread: dict[int, dict[str, str]] = {}
        self._policies: list[str] = []
        self._rls_enabled: set[str] = set()
        self._lock = threading.RLock()

    # -- helpers ------------------------------------------------------------

    def _tgucs(self) -> dict[str, str]:
        tid = threading.get_ident()
        bucket = self._gucs_by_thread.get(tid)
        if bucket is None:
            bucket = {}
            self._gucs_by_thread[tid] = bucket
        return bucket

    @property
    def gucs(self) -> dict[str, str]:
        return dict(self._tgucs())

    @property
    def policies(self) -> list[str]:
        return list(self._policies)

    @property
    def rls_enabled(self) -> set[str]:
        return set(self._rls_enabled)

    def seed(self, table: str, rows: list[dict]) -> None:
        with self._lock:
            self._rows[table] = list(rows)

    def fetchall(self, table: str) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._rows.get(table, [])]

    # -- protocol -----------------------------------------------------------

    def execute(self, sql: str, *args) -> _StubResult:
        s = sql.strip().lower()
        with self._lock:
            if s.startswith("select set_config("):
                key = self._extract_set_config_key(sql)
                self._tgucs()[key] = "" if not args else str(args[0])
                return _StubResult([])
            if s.startswith("set local"):
                tail = sql.split("=", 1)
                if len(tail) == 2:
                    key = tail[0].split()[-1].strip().strip(";")
                    self._tgucs()[key] = tail[1].strip().strip(";").strip("'")
                return _StubResult([])
            if "alter table" in s and "enable row level security" in s:
                parts = sql.split()
                lower_parts = [p.lower() for p in parts]
                if "table" in lower_parts:
                    tbl = parts[lower_parts.index("table") + 1].strip(";")
                    self._rls_enabled.add(tbl)
                return _StubResult([])
            if s.startswith("drop policy"):
                return _StubResult([])
            if s.startswith("create policy"):
                name = sql.split("CREATE POLICY", 1)[1].split("ON", 1)[0].strip()
                self._policies.append(name)
                return _StubResult([])
            if s.startswith("create table"):
                return _StubResult([])
            if s.startswith("create index"):
                return _StubResult([])
            if s.startswith("insert into"):
                self._maybe_record_insert(sql, args)
                return _StubResult([])
            if s.startswith("select clock_timestamp()"):
                # Return a sentinel row so the chaos harness can spot it.
                return _StubResult([{"now_skewed": "2026-07-04T00:00:00Z"}])
            if s.startswith("select pg_disk_usage()"):
                return _StubResult([{"pct_used": 90}])
            if s.startswith("select current_setting("):
                key = self._extract_set_config_key(sql)
                val = self._tgucs().get(key, "")
                return _StubResult([{"current_setting": val}])
        return _StubResult([])

    @staticmethod
    def _extract_set_config_key(sql: str) -> str:
        inside = sql.split("set_config(", 1)[1].split(",", 1)[0]
        return inside.strip().strip("'").strip('"')

    def _maybe_record_insert(self, sql: str, args: tuple) -> None:
        s = sql.lower()
        if s.startswith("insert into tenants"):
            row = {
                "id": str(args[0]),
                "display_name": str(args[1]) if len(args) > 1 else "",
            }
            self._rows.setdefault("tenants", []).append(row)
            return
        if s.startswith("insert into chapters"):
            row = {
                "id": str(args[0]),
                "tenant_id": str(args[1]),
                "project_id": str(args[2]),
                "title": str(args[3]) if len(args) > 3 else "",
                "body_md": str(args[4]) if len(args) > 4 else "",
                "state": str(args[5]) if len(args) > 5 else "draft",
            }
            self._rows.setdefault("chapters", []).append(row)
            return
        if s.startswith("insert into audit_events"):
            row = {
                "id": str(args[0]),
                "tenant_id": str(args[1]) if len(args) > 1 else "",
                "action": str(args[2]) if len(args) > 2 else "",
            }
            self._rows.setdefault("audit_events", []).append(row)
            return


__all__ = ["_StubAsyncpgConnection", "_StubResult"]