"""Alert noise reduction primitives (V2.5 / ADR-0030).

Public surface
--------------
* :class:`InhibitRule` — a single Prometheus-compatible inhibit rule:
  when the source alert fires, suppress matching target alerts for a
  fixed duration (Google SRE Workbook / Alertmanager schema).
* :class:`RouteRule` — a single severity → receiver route, e.g.
  ``severity=p0 → pagerduty-p0``.
* :class:`AlertNoiseReducer` — holds the catalog of inhibit + route
  rules and renders them as the Prometheus ``inhibit_rules`` /
  Alertmanager ``route`` payload (no custom logic; this is a thin
  wrapper over the canonical schemas).
* :func:`load_inhibit_rules` — load ``observability/inhibits.yml`` into
  an :class:`AlertNoiseReducer` (used by the test suite and the
  Alertmanager config generator).

Hard guard rails (CLAUDE.md / pre-write hook):
* No metric string contains ``core_body`` (run by
  ``scripts/pre_write_hook.py``).
* Inhibit rules use the Prometheus ``inhibit_rule`` schema; route
  rules use the Alertmanager ``route`` schema.  We do NOT reimplement
  matching in Python.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ReceiverChannel(str, Enum):
    """Where an alert gets sent (Alertmanager ``receiver``)."""

    PAGERDUTY_P0 = "pagerduty-p0"
    SLACK_P1 = "slack-p1"
    EMAIL_DIGEST_P2 = "email-digest-p2"


# ---------------------------------------------------------------------------
# Inhibit rule (Prometheus Alertmanager schema)
# ---------------------------------------------------------------------------


_DURATION_RE = re.compile(r"^\d+[mhd]$")
_LABEL_KEY_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


class InhibitRule(BaseModel):
    """One Prometheus Alertmanager ``inhibit_rule`` entry.

    When ``source`` is firing AND ``target`` is firing AND every label
    in ``match`` matches on both alerts, ``target`` is suppressed for
    ``duration`` minutes.  Mirrors the Alertmanager schema:

        inhibit_rules:
          - source_matchers: [severity="p0"]
            target_matchers: [severity="p1"]
            matchers: ["service=ws"]
            equal: ["alertname"]

    We deliberately use ``source_matchers`` / ``target_matchers`` /
    ``matchers`` / ``equal`` field names so the rendered YAML is a
    drop-in for the Alertmanager config.
    """

    source: str = Field(..., description="Alertname that triggers the inhibition")
    target: str = Field(..., description="Alertname that is suppressed when source fires")
    match: dict[str, str] = Field(
        default_factory=dict,
        description="Labels that must match between source and target",
    )
    duration_minutes: int = Field(
        ...,
        gt=0,
        le=24 * 60,
        description=(
            "Suppression window in minutes (Alertmanager uses an "
            "equivalent `duration` field for `repeat_interval`-style behaviour)"
        ),
    )

    @field_validator("match")
    @classmethod
    def _validate_match_labels(cls, v: dict[str, str]) -> dict[str, str]:
        for k in v:
            if not _LABEL_KEY_RE.match(k):
                raise ValueError(f"invalid label key: {k!r}")
        return v


# ---------------------------------------------------------------------------
# Route rule (Alertmanager route schema)
# ---------------------------------------------------------------------------


class RouteRule(BaseModel):
    """One severity → receiver route (Alertmanager ``routes`` entry)."""

    severity: str = Field(
        ...,
        description="Severity label value that this route matches (e.g. 'p0')",
    )
    receiver: ReceiverChannel = Field(
        ...,
        description="The Alertmanager receiver to route matching alerts to",
    )
    team: str = Field(
        default="web-monolith",
        description="Routing team label — only used for ops dashboards",
    )
    group_by: list[str] = Field(
        default_factory=lambda: ["alertname", "service"],
        description="Alertmanager ``group_by`` labels",
    )

    @field_validator("severity")
    @classmethod
    def _validate_severity(cls, v: str) -> str:
        if v not in ("p0", "p1", "p2"):
            raise ValueError(f"severity must be p0/p1/p2, got {v!r}")
        return v


# ---------------------------------------------------------------------------
# AlertNoiseReducer (catalog)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AlertNoiseReducer:
    """Bundle of inhibit + route rules (the V2.5 alert noise contract).

    Immutable.  Render via :meth:`to_alertmanager_inhibits` and
    :meth:`to_alertmanager_routes` to feed the Alertmanager config.
    """

    inhibit_rules: list[InhibitRule] = field(default_factory=list)
    route_rules: list[RouteRule] = field(default_factory=list)

    def to_alertmanager_inhibits(self) -> list[dict[str, Any]]:
        """Render inhibit rules in Alertmanager schema.

        Shape per entry::

            {
              "source_matchers": ["alertname=<source>"],
              "target_matchers": ["alertname=<target>"],
              "matchers": ["<key>=<value>", ...],   # shared label contract
              "equal": ["alertname", ...],          # labels that must be equal
            }
        """
        out: list[dict[str, Any]] = []
        for rule in self.inhibit_rules:
            matchers = [f'{k}="{v}"' for k, v in rule.match.items()]
            out.append(
                {
                    "source_matchers": [f'alertname="{rule.source}"'],
                    "target_matchers": [f'alertname="{rule.target}"'],
                    "matchers": matchers,
                    "equal": ["alertname", *sorted(rule.match.keys())],
                }
            )
        return out

    def to_alertmanager_routes(self) -> list[dict[str, Any]]:
        """Render route rules as the ``route.routes[]`` array."""
        out: list[dict[str, Any]] = []
        for rule in self.route_rules:
            out.append(
                {
                    "match": {"severity": rule.severity},
                    "receiver": rule.receiver.value,
                    "group_by": rule.group_by,
                    "continue": False,
                }
            )
        return out


# ---------------------------------------------------------------------------
# YAML loader
# ---------------------------------------------------------------------------


def load_inhibit_rules(path: Path | str) -> AlertNoiseReducer:
    """Load an ``inhibits.yml`` file into an :class:`AlertNoiseReducer`.

    The file shape (see ``observability/inhibits.yml``):

        inhibit_rules:
          - source: WSQueueDepthTooHigh
            target: WSQueueDepthHigh
            match: { service: ws }
            duration: 30m
        route_rules:
          - severity: p0
            receiver: pagerduty-p0

    The ``duration`` field is parsed from ``30m`` / ``2h`` / ``1d`` to
    integer minutes so the resulting ``InhibitRule.duration_minutes`` is
    JSON-serialisable for the Alertmanager config generator.
    """
    path = Path(path)
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    inhibit_rules: list[InhibitRule] = []
    for entry in raw.get("inhibit_rules", []) or []:
        duration = entry["duration"]
        if not _DURATION_RE.match(duration):
            raise ValueError(
                f"inhibit rule duration must be like '30m' / '2h' / '1d'; got {duration!r}"
            )
        magnitude = int(duration[:-1])
        unit = duration[-1]
        minutes = magnitude * (60 if unit == "h" else 24 * 60 if unit == "d" else 1)
        inhibit_rules.append(
            InhibitRule(
                source=entry["source"],
                target=entry["target"],
                match=entry.get("match", {}),
                duration_minutes=minutes,
            )
        )

    route_rules: list[RouteRule] = []
    for entry in raw.get("route_rules", []) or []:
        route_rules.append(
            RouteRule(
                severity=entry["severity"],
                receiver=ReceiverChannel(entry["receiver"]),
                team=entry.get("team", "web-monolith"),
                group_by=entry.get("group_by", ["alertname", "service"]),
            )
        )

    return AlertNoiseReducer(
        inhibit_rules=inhibit_rules, route_rules=route_rules
    )


__all__ = [
    "ReceiverChannel",
    "InhibitRule",
    "RouteRule",
    "AlertNoiseReducer",
    "load_inhibit_rules",
]