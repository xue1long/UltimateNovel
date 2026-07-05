"""Per-voice pricing data class + admin CRUD (V2.8 task 1).

Three pieces:

* :class:`VoicePricing` — pydantic DTO that carries the price + revenue
  split for a single voice listing.
* :class:`VoicePricingStore` — in-memory + SQLite-backed CRUD layer.
  SQLite path is opt-in via the ``db_path`` arg; production will
  share the existing ``~/.novel-fusion/ab_tests.db`` file (single
  source of truth for marketplace data).
* :class:`PricingAdmin` — admin-facing facade over the store.  Adds
  audit-row emission so every admin change is forensically traceable.

Numeric invariants (enforced as validators):

* ``unit_amount_cents >= 0``
* ``0 <= platform_fee_pct <= 100``
* ``currency`` is a 3-letter ISO-4217 code (uppercase)
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator


_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _utc_now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_pricing_id() -> str:
    return uuid.uuid4().hex


class VoicePricing(BaseModel):
    """Price + revenue split for a single voice listing.

    ``voice_id`` is the marketplace-level identifier (matches
    ``voice_library.VoiceProfile.voice_id``).  ``owner_tenant_id``
    carries the tenant that owns the voice + receives the payout.
    ``platform_fee_pct`` is the percentage of each sale kept by the
    platform; the remainder flows to the owner via Stripe Connect.
    """

    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(..., min_length=1, max_length=256)
    owner_tenant_id: str = Field(..., min_length=1, max_length=64)
    unit_amount_cents: int = Field(..., ge=0, le=10_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    platform_fee_pct: float = Field(default=15.0, ge=0.0, le=100.0)
    stripe_account_id: str | None = None
    updated_at: str = Field(default_factory=_utc_now_iso)
    updated_by: str = Field(default="system", max_length=128)

    @field_validator("currency")
    @classmethod
    def _currency_must_be_iso(cls, value: str) -> str:
        if not _CURRENCY_RE.match(value):
            raise ValueError(
                f"currency {value!r} must be a 3-letter ISO-4217 code"
            )
        return value

    def to_row(self) -> dict[str, Any]:
        return {
            "voice_id": self.voice_id,
            "owner_tenant_id": self.owner_tenant_id,
            "unit_amount_cents": int(self.unit_amount_cents),
            "currency": self.currency,
            "platform_fee_pct": float(self.platform_fee_pct),
            "stripe_account_id": self.stripe_account_id,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "VoicePricing":
        return cls(
            voice_id=row["voice_id"],
            owner_tenant_id=row["owner_tenant_id"],
            unit_amount_cents=int(row["unit_amount_cents"]),
            currency=row["currency"],
            platform_fee_pct=float(row["platform_fee_pct"]),
            stripe_account_id=row.get("stripe_account_id"),
            updated_at=row.get("updated_at") or _utc_now_iso(),
            updated_by=row.get("updated_by") or "system",
        )


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class VoicePricingStore:
    """CRUD layer for voice pricing.

    Two backends:

    * **In-memory** (``db_path=None``) — used by tests and by the
      FastAPI singleton in dev.  Thread-safe via a single lock.
    * **SQLite** (``db_path="<file>"`` or ``":memory:"``) — production
      path.  Shares the marketplace SQLite file so all marketplace
      data lives in one place.

    The schema:

    .. code-block:: sql

        CREATE TABLE voice_pricing (
            voice_id           TEXT PRIMARY KEY,
            owner_tenant_id    TEXT NOT NULL,
            unit_amount_cents  INTEGER NOT NULL,
            currency           TEXT NOT NULL,
            platform_fee_pct   REAL NOT NULL,
            stripe_account_id  TEXT,
            updated_at         TEXT NOT NULL,
            updated_by         TEXT NOT NULL
        );
    """

    _SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS voice_pricing (
        voice_id           TEXT PRIMARY KEY,
        owner_tenant_id    TEXT NOT NULL,
        unit_amount_cents  INTEGER NOT NULL,
        currency           TEXT NOT NULL,
        platform_fee_pct   REAL NOT NULL,
        stripe_account_id  TEXT,
        updated_at         TEXT NOT NULL,
        updated_by         TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_voice_pricing_owner
        ON voice_pricing (owner_tenant_id);
    """

    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._memory: dict[str, VoicePricing] = {}
        if db_path:
            self._init_sqlite(db_path)

    @classmethod
    def in_memory(cls) -> "VoicePricingStore":
        return cls(db_path=None)

    # -- public CRUD -----------------------------------------------------

    def upsert(self, pricing: VoicePricing) -> VoicePricing:
        with self._lock:
            if self._db_path is None:
                self._memory[pricing.voice_id] = pricing
                return pricing
            self._upsert_sqlite(pricing)
            return pricing

    def get(self, voice_id: str) -> VoicePricing | None:
        with self._lock:
            if self._db_path is None:
                return self._memory.get(voice_id)
            return self._get_sqlite(voice_id)

    def list_for_owner(self, owner_tenant_id: str) -> list[VoicePricing]:
        with self._lock:
            if self._db_path is None:
                return [
                    p for p in self._memory.values()
                    if p.owner_tenant_id == owner_tenant_id
                ]
            return self._list_for_owner_sqlite(owner_tenant_id)

    def delete(self, voice_id: str) -> bool:
        with self._lock:
            if self._db_path is None:
                return self._memory.pop(voice_id, None) is not None
            return self._delete_sqlite(voice_id)

    # -- SQLite plumbing -------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        assert self._db_path is not None
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite(self, db_path: str) -> None:
        # Re-use the existing marketplace DB by attaching the schema
        # to the same file. If the file path points to the marketplace
        # DB, all V2.7 tables already exist; we just append our own.
        if db_path != ":memory:":
            p = Path(db_path)
            p.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(self._SCHEMA_SQL)
            conn.commit()

    def _upsert_sqlite(self, pricing: VoicePricing) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO voice_pricing (
                    voice_id, owner_tenant_id, unit_amount_cents, currency,
                    platform_fee_pct, stripe_account_id, updated_at, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(voice_id) DO UPDATE SET
                    owner_tenant_id = excluded.owner_tenant_id,
                    unit_amount_cents = excluded.unit_amount_cents,
                    currency = excluded.currency,
                    platform_fee_pct = excluded.platform_fee_pct,
                    stripe_account_id = excluded.stripe_account_id,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    pricing.voice_id,
                    pricing.owner_tenant_id,
                    int(pricing.unit_amount_cents),
                    pricing.currency,
                    float(pricing.platform_fee_pct),
                    pricing.stripe_account_id,
                    pricing.updated_at,
                    pricing.updated_by,
                ),
            )
            conn.commit()

    def _get_sqlite(self, voice_id: str) -> VoicePricing | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM voice_pricing WHERE voice_id = ?",
                (voice_id,),
            ).fetchone()
            if row is None:
                return None
            return VoicePricing.from_row(dict(row))

    def _list_for_owner_sqlite(self, owner_tenant_id: str) -> list[VoicePricing]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM voice_pricing WHERE owner_tenant_id = ?",
                (owner_tenant_id,),
            ).fetchall()
            return [VoicePricing.from_row(dict(r)) for r in rows]

    def _delete_sqlite(self, voice_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM voice_pricing WHERE voice_id = ?",
                (voice_id,),
            )
            conn.commit()
            return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Admin facade
# ---------------------------------------------------------------------------


class PricingAdmin:
    """Operator-facing facade over :class:`VoicePricingStore`.

    Adds:

    * ``updated_by`` stamping from the admin actor id.
    * An optional ``audit_fn`` callback so every admin change emits
      a :class:`web_monolith.audit.models.AuditEvent` row.  The
      callback signature is ``(event_dict) -> None`` and may be
      omitted — the admin still works without an audit trail.

    Methods mirror the REST endpoints exposed in
    :mod:`web_monolith.routes.billing`.
    """

    def __init__(
        self,
        store: VoicePricingStore,
        audit_fn: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.store = store
        self.audit_fn = audit_fn

    def set_pricing(
        self,
        *,
        voice_id: str,
        owner_tenant_id: str,
        unit_amount_cents: int,
        currency: str = "USD",
        platform_fee_pct: float = 15.0,
        stripe_account_id: str | None = None,
        actor_id: str = "admin",
    ) -> VoicePricing:
        """Upsert a voice's pricing.  Emits ``BILLING_PRICING_UPSERT`` audit."""
        pricing = VoicePricing(
            voice_id=voice_id,
            owner_tenant_id=owner_tenant_id,
            unit_amount_cents=int(unit_amount_cents),
            currency=currency,
            platform_fee_pct=float(platform_fee_pct),
            stripe_account_id=stripe_account_id,
            updated_by=actor_id,
        )
        self.store.upsert(pricing)
        self._emit_audit(
            action="BILLING_PRICING_UPSERT",
            voice_id=voice_id,
            actor_id=actor_id,
            payload={
                "unit_amount_cents": pricing.unit_amount_cents,
                "currency": pricing.currency,
                "platform_fee_pct": pricing.platform_fee_pct,
                "owner_tenant_id": owner_tenant_id,
            },
        )
        return pricing

    def delete_pricing(
        self, *, voice_id: str, actor_id: str = "admin"
    ) -> bool:
        """Delete a voice's pricing.  Emits ``BILLING_PRICING_DELETE`` audit."""
        ok = self.store.delete(voice_id)
        if ok:
            self._emit_audit(
                action="BILLING_PRICING_DELETE",
                voice_id=voice_id,
                actor_id=actor_id,
                payload={},
            )
        return ok

    # -- helpers ---------------------------------------------------------

    def _emit_audit(
        self,
        *,
        action: str,
        voice_id: str,
        actor_id: str,
        payload: dict[str, Any],
    ) -> None:
        if self.audit_fn is None:
            return
        event = {
            "id": uuid.uuid4().hex[:16],
            "ts": _utc_now_iso(),
            "actor_id": actor_id,
            "action": action,
            "target_type": "voice_pricing",
            "target_id": voice_id,
            "payload": payload,
        }
        try:
            self.audit_fn(event)
        except Exception:  # noqa: BLE001 - never let audit fail the write path
            return


__all__ = [
    "VoicePricing",
    "VoicePricingStore",
    "PricingAdmin",
]


# JSON helper kept here so the storage layer can serialize without
# reaching back to the top-level ``json`` import (also useful when the
# import path is frozen for PyInstaller).
def _dumps_canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)