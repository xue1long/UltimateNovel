"""Monthly PDF invoice generation (V2.8 task 1).

Pure-Python rendering via :mod:`fpdf2`.  No network calls; everything
is computed from the input data.  The PDF is generated as ``bytes``
so the route handler can stream it straight to the HTTP client with
a ``Content-Type: application/pdf`` header.

Concepts:

* :class:`InvoiceLineItem` — one charge on the invoice (a single
  voice purchase or a Stripe Connect fee).
* :class:`MonthlyInvoice` — the rendered invoice: a month tag
  (``YYYY-MM``), a tenant id, the line items, and the totals.
* :class:`InvoiceGenerator` — turns :class:`MonthlyInvoice` into a
  PDF byte string.  Stateless; safe to instantiate per-request.

Formatting choices:

* Currency is rendered with a thousands separator + the ISO-4217
  code as a suffix (``USD 1,234``).  This matches Stripe's default
  dashboard display.
* The platform fee is shown separately from the owner payout so the
  invoice reads the same for both parties.
* Locale: en-US only for V2.8; a future i18n pass can add per-locale
  formatting via :class:`InvoiceGenerator` subclasses.
"""
from __future__ import annotations

import datetime as _dt
import io
from dataclasses import dataclass, field
from typing import Iterable

from fpdf import FPDF
from fpdf.enums import XPos, YPos


_MONTH_RE = r"^\d{4}-(0[1-9]|1[0-2])$"


def _now_utc() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


@dataclass
class InvoiceLineItem:
    """A single line item on a monthly invoice.

    Parameters
    ----------
    description:
        Human-readable label.  Defaults to ``"voice:<id>"`` so the
        caller only has to supply the voice id + amounts.
    voice_id:
        The marketplace voice identifier.  Optional — non-voice
        line items (e.g. platform fees, refunds) may set it to
        ``None``.
    quantity:
        Number of units sold / billed.  Always >= 1.
    unit_amount_cents:
        Per-unit price in the smallest currency unit (cents for USD).
    """

    description: str
    quantity: int
    unit_amount_cents: int
    voice_id: str | None = None

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("quantity must be >= 1")
        if self.unit_amount_cents < 0:
            raise ValueError("unit_amount_cents must be >= 0")

    @property
    def total_cents(self) -> int:
        return int(self.quantity) * int(self.unit_amount_cents)


@dataclass
class MonthlyInvoice:
    """A monthly invoice for a single tenant.

    Parameters
    ----------
    tenant_id:
        The tenant that owns the invoice.
    month:
        ``YYYY-MM`` string identifying the billing month.  Validated
        by :meth:`__post_init__`.
    currency:
        ISO-4217 3-letter code (uppercase).  Line items are assumed
        to be in the same currency; cross-currency invoices are not
        supported in V2.8.
    line_items:
        The invoice entries.
    invoice_number:
        Optional human-readable invoice id (``INV-2026-07-0001``).
        Generated automatically when omitted.
    """

    tenant_id: str
    month: str
    currency: str
    line_items: list[InvoiceLineItem] = field(default_factory=list)
    invoice_number: str | None = None

    def __post_init__(self) -> None:
        if not self.tenant_id:
            raise ValueError("tenant_id must be non-empty")
        # Inline regex check so the failure mode is loud.
        import re

        if not re.match(_MONTH_RE, self.month):
            raise ValueError(
                f"month {self.month!r} must match YYYY-MM (e.g. 2026-07)"
            )
        if len(self.currency) != 3 or not self.currency.isupper():
            raise ValueError(
                f"currency {self.currency!r} must be a 3-letter uppercase ISO code"
            )
        if self.invoice_number is None:
            self.invoice_number = self._generate_invoice_number()

    # -- totals -----------------------------------------------------------

    @property
    def subtotal_cents(self) -> int:
        return sum(item.total_cents for item in self.line_items)

    @property
    def total_cents(self) -> int:
        # V2.8: no tax line — total == subtotal.
        return self.subtotal_cents

    # -- helpers ----------------------------------------------------------

    def _generate_invoice_number(self) -> str:
        # Deterministic per-month id so two invoices for the same tenant
        # in the same month carry distinct suffixes when more than one
        # invoice is generated (a rare case but possible for mid-month
        # corrections).
        ts = _now_utc().strftime("%H%M%S")
        return f"INV-{self.tenant_id[:8]}-{self.month.replace('-', '')}-{ts}"


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------


class InvoiceGenerator:
    """Renders a :class:`MonthlyInvoice` to a PDF byte string.

    Stateless + safe to instantiate per-request.  The font choice is
    the FPDF default (Helvetica) so no font files need to be bundled.
    """

    PLATFORM_NAME = "novel-fusion voice marketplace"

    def render(self, invoice: MonthlyInvoice) -> bytes:
        """Render ``invoice`` to a PDF byte string."""
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # Header
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 10, "INVOICE", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, self.PLATFORM_NAME, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

        # Meta block — two-column table
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, "Invoice #", border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, invoice.invoice_number or "", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, "Billing month", border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, invoice.month, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, "Tenant", border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, invoice.tenant_id, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, "Currency", border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, invoice.currency, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, "Issued at", border=0)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _now_utc().strftime("%Y-%m-%d %H:%M UTC"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.ln(4)

        # Line items table
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(240, 240, 240)
        col_widths = [90, 20, 35, 35]
        headers = ["Description", "Qty", "Unit price", "Total"]
        for header, w in zip(headers, col_widths):
            pdf.cell(w, 8, header, border=1, fill=True)
        pdf.ln(8)

        pdf.set_font("Helvetica", "", 10)
        if not invoice.line_items:
            pdf.cell(
                sum(col_widths), 8, "(no line items)",
                border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT,
            )
        else:
            for item in invoice.line_items:
                pdf.cell(col_widths[0], 8, item.description[:48], border=1)
                pdf.cell(col_widths[1], 8, str(item.quantity), border=1, align="R")
                pdf.cell(
                    col_widths[2], 8,
                    self._fmt_money(item.unit_amount_cents, invoice.currency),
                    border=1, align="R",
                )
                pdf.cell(
                    col_widths[3], 8,
                    self._fmt_money(item.total_cents, invoice.currency),
                    border=1, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT,
                )

        pdf.ln(2)

        # Totals block — right-aligned
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(140, 8, "Total", border=0, align="R")
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(
            50, 8,
            self._fmt_money(invoice.total_cents, invoice.currency),
            border=1, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT,
        )

        pdf.ln(6)
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(
            0, 5,
            "Generated by novel-fusion voice marketplace (test mode).",
            new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C",
        )
        pdf.cell(
            0, 5,
            "Questions? billing@novel-fusion.local",
            new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C",
        )

        # ``bytes()`` returns the PDF directly in modern fpdf2.
        raw = bytes(pdf.output())
        return raw

    # -- formatting -------------------------------------------------------

    @staticmethod
    def _fmt_money(amount_cents: int, currency: str) -> str:
        """Format ``amount_cents`` as ``<currency> <amount>``.

        Renders the cents as a 2-decimal float with a thousands
        separator.  Pure stdlib — no locale dependency.
        """
        whole = int(amount_cents) // 100
        cents = int(amount_cents) % 100
        # Manual thousands separator — locale.format_string pulls in
        # the user's OS locale which is wrong for an invoice (we want
        # the reader's locale, not the server's).
        whole_str = f"{whole:,}"
        return f"{currency} {whole_str}.{cents:02d}"


# ---------------------------------------------------------------------------
# Convenience builders
# ---------------------------------------------------------------------------


def build_invoice_from_pricing(
    *,
    tenant_id: str,
    month: str,
    currency: str,
    purchases: Iterable[tuple[str, int, int]],
    invoice_number: str | None = None,
) -> MonthlyInvoice:
    """Build a :class:`MonthlyInvoice` from ``(voice_id, qty, unit_cents)`` triples.

    Useful from the route handler: the caller supplies the per-voice
    counts from the marketplace DB and gets a fully-populated invoice.
    """
    items: list[InvoiceLineItem] = []
    for voice_id, qty, unit_cents in purchases:
        items.append(
            InvoiceLineItem(
                description=f"voice:{voice_id}",
                voice_id=voice_id,
                quantity=int(qty),
                unit_amount_cents=int(unit_cents),
            )
        )
    return MonthlyInvoice(
        tenant_id=tenant_id,
        month=month,
        currency=currency,
        line_items=items,
        invoice_number=invoice_number,
    )


def render_to_bytes(invoice: MonthlyInvoice) -> bytes:
    """One-shot helper: build + render in a single call."""
    return InvoiceGenerator().render(invoice)


__all__ = [
    "InvoiceLineItem",
    "MonthlyInvoice",
    "InvoiceGenerator",
    "build_invoice_from_pricing",
    "render_to_bytes",
]