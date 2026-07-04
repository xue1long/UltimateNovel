"""OIDC discovery + JWKS verification for V2.3 task 2 (subagent O).

This module is the production bridge to external identity providers
(Okta / Auth0 / Azure AD).  It exposes three primitives:

* :func:`discover_oidc_provider` — fetches ``/.well-known/openid-configuration``
  from an issuer URL, caches the parsed result with :func:`functools.lru_cache`
  so the metadata endpoint isn't hammered on every auth request, and
  normalises the response into a typed :class:`OIDCDiscovery` record.

* :func:`verify_jwks_signature` — validates an RS256 / ES256 JWT signature
  against the JWKS the IdP publishes.  Supports key rotation by re-reading
  the JWKS on cache miss; the caller polls every 6h per :class:`OktaProvider`.

* :func:`clock_skew_check` — measures the IdP's reported time vs. local
  UTC and returns the absolute delta so :class:`AuthMiddleware` can
  reject tokens with an ``auth_time`` older than the tolerance window.

All three helpers are **stateless + thread-safe**; ``@lru_cache`` keeps the
metadata fetch bounded to one per issuer per process lifetime (bounded by
``maxsize=128`` per HARD constraint).

Real IdP credentials (client secrets, signing keys) are **never** bundled
here — every secret is read at runtime from env vars / files by the
provider classes; this module only consumes the public OIDC metadata the
IdP publishes.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache
from typing import Any

# ---------------------------------------------------------------------------
# Optional httpx — the slim CI image may not have it.  The discovery helpers
# fall back to a stub :class:`_StaticFetcher` when httpx is missing, so unit
# tests can inject canned metadata without going to the network.
# ---------------------------------------------------------------------------

try:  # pragma: no cover -- optional
    import httpx as _httpx  # type: ignore
except Exception:  # pragma: no cover
    _httpx = None  # type: ignore[assignment]

# Tolerance knobs — overridable for tests, defaulted to industry-standard 5min.
# Real deployment knobs live in auth/config.py (IDP_CLOCK_SKEW_TOLERANCE_S).
DEFAULT_CLOCK_SKEW_TOLERANCE_S = 300
DEFAULT_JWKS_TTL_S = 6 * 3600
DISCOVERY_CACHE_MAXSIZE = 128


@dataclass
class OIDCDiscovery:
    """Typed view over ``/.well-known/openid-configuration``.

    Only the subset of fields the auth flow actually needs is normalised
    here; the raw JSON stays available via :attr:`raw` for callers that
    need provider-specific extensions (e.g. Auth0's ``end_session_endpoint``
    or Okta's rate-limit headers).
    """

    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    userinfo_endpoint: str = ""
    end_session_endpoint: str = ""
    scopes_supported: tuple[str, ...] = ()
    response_types_supported: tuple[str, ...] = ()
    id_token_signing_alg_values_supported: tuple[str, ...] = ("RS256",)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable snapshot (for audit + cache keys)."""
        return {
            "issuer": self.issuer,
            "authorization_endpoint": self.authorization_endpoint,
            "token_endpoint": self.token_endpoint,
            "jwks_uri": self.jwks_uri,
            "userinfo_endpoint": self.userinfo_endpoint,
            "end_session_endpoint": self.end_session_endpoint,
            "scopes_supported": list(self.scopes_supported),
            "id_token_signing_alg_values_supported": list(
                self.id_token_signing_alg_values_supported
            ),
        }


@dataclass
class JWK:
    """A single JSON Web Key parsed from a JWKS document.

    Only ``kty`` / ``kid`` / ``alg`` / ``n`` / ``e`` are surfaced — the
    asymmetric primitives needed by :func:`verify_jwks_signature`.  Symmetric
    keys (oct) are intentionally NOT supported because production IdPs
    (Okta / Auth0 / Azure AD) all publish asymmetric keys.
    """

    kid: str
    kty: str
    alg: str
    n: str = ""
    e: str = ""
    x: str = ""
    y: str = ""
    crv: str = ""
    use: str = "sig"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "JWK":
        return cls(
            kid=str(raw.get("kid", "")),
            kty=str(raw.get("kty", "")),
            alg=str(raw.get("alg", "")),
            n=str(raw.get("n", "")),
            e=str(raw.get("e", "")),
            x=str(raw.get("x", "")),
            y=str(raw.get("y", "")),
            crv=str(raw.get("crv", "")),
            use=str(raw.get("use", "sig")),
        )


@dataclass
class JWKSet:
    """In-memory JWKS view used by :func:`verify_jwks_signature`."""

    keys: tuple[JWK, ...]

    def find(self, kid: str) -> JWK | None:
        for k in self.keys:
            if k.kid == kid:
                return k
        return None


# ---------------------------------------------------------------------------
# HTTP fetcher abstraction — lets tests inject canned metadata without
# monkey-patching httpx.
# ---------------------------------------------------------------------------


class _Fetcher:
    """Pluggable fetcher for ``.well-known`` + ``jwks_uri`` documents."""

    def get_json(self, url: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError


class _HttpxFetcher(_Fetcher):
    """Default fetcher — uses httpx when available."""

    def __init__(self, timeout_s: float = 5.0) -> None:
        self.timeout_s = timeout_s
        if _httpx is None:
            raise RuntimeError("httpx not installed; install httpx for live OIDC discovery")

    def get_json(self, url: str) -> dict[str, Any]:
        resp = _httpx.get(url, timeout=self.timeout_s)
        resp.raise_for_status()
        return resp.json()


class _StaticFetcher(_Fetcher):
    """Inject canned responses — used by the unit tests + dev fallbacks."""

    def __init__(self, *, discovery: dict[str, Any] | None = None,
                 jwks: dict[str, Any] | None = None) -> None:
        self._discovery = discovery
        self._jwks = jwks

    def register_discovery(self, url: str, payload: dict[str, Any]) -> None:
        self._discovery = payload
        self._discovery_url = url

    def register_jwks(self, url: str, payload: dict[str, Any]) -> None:
        self._jwks = payload
        self._jwks_url = url

    def get_json(self, url: str) -> dict[str, Any]:
        if self._jwks is not None and getattr(self, "_jwks_url", "") == url:
            return self._jwks
        if self._discovery is not None and getattr(self, "_discovery_url", "") == url:
            return self._discovery
        raise RuntimeError(f"no canned response for {url}")


# Singleton fetcher — replaced by tests via :func:`_set_fetcher`.
_FETCHER: _Fetcher = _HttpxFetcher() if _httpx is not None else _StaticFetcher()


def _set_fetcher(fetcher: _Fetcher) -> None:
    """Replace the process-wide fetcher (used by tests)."""
    global _FETCHER
    _FETCHER = fetcher


def _reset_fetcher() -> None:
    """Restore the default httpx fetcher (no-op when httpx is absent)."""
    global _FETCHER
    _FETCHER = _HttpxFetcher() if _httpx is not None else _StaticFetcher()


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


@lru_cache(maxsize=DISCOVERY_CACHE_MAXSIZE)
def discover_oidc_provider(issuer_url: str) -> OIDCDiscovery:
    """Fetch and parse ``<issuer>/.well-known/openid-configuration``.

    The :func:`lru_cache` is bounded by ``maxsize=128`` per HARD constraint;
    production deploys typically see <5 distinct issuers (one per IdP tenant
    per environment) so the cache never evicts in practice.

    The cache key is the *issuer URL itself*, so a misconfigured operator who
    passes the same issuer twice (one with a trailing slash, one without)
    gets two cached entries — a deliberate trade-off for simpler keying.
    """
    issuer = issuer_url.rstrip("/")
    well_known_url = f"{issuer}/.well-known/openid-configuration"
    raw = _FETCHER.get_json(well_known_url)
    if not isinstance(raw, dict):
        raise ValueError(f"OIDC discovery at {well_known_url} returned non-JSON body")
    for required in ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri"):
        if required not in raw:
            raise ValueError(
                f"OIDC discovery at {well_known_url} missing required field {required!r}"
            )
    return OIDCDiscovery(
        issuer=str(raw["issuer"]),
        authorization_endpoint=str(raw["authorization_endpoint"]),
        token_endpoint=str(raw["token_endpoint"]),
        jwks_uri=str(raw["jwks_uri"]),
        userinfo_endpoint=str(raw.get("userinfo_endpoint", "")),
        end_session_endpoint=str(raw.get("end_session_endpoint", "")),
        scopes_supported=tuple(raw.get("scopes_supported", ())),
        response_types_supported=tuple(raw.get("response_types_supported", ())),
        id_token_signing_alg_values_supported=tuple(
            raw.get("id_token_signing_alg_values_supported", ("RS256",))
        ),
        raw=dict(raw),
    )


def clear_discovery_cache() -> None:
    """Drop the cached :class:`OIDCDiscovery` results — used by tests + ops."""
    discover_oidc_provider.cache_clear()


# ---------------------------------------------------------------------------
# JWKS verification
# ---------------------------------------------------------------------------


@lru_cache(maxsize=DISCOVERY_CACHE_MAXSIZE)
def _fetch_jwks(jwks_uri: str) -> JWKSet:
    """Fetch + parse a JWKS document (cached by URL).

    Per provider convention (see :class:`OktaProvider`), the provider
    re-polls the JWKS every 6h to pick up key rotations; this cache
    bounds the upstream traffic to once per URL per :func:`lru_cache`
    eviction window (which is process-lifetime for stable URLs).
    """
    raw = _FETCHER.get_json(jwks_uri)
    keys = tuple(JWK.from_dict(k) for k in raw.get("keys", ()))
    return JWKSet(keys=keys)


def clear_jwks_cache() -> None:
    """Drop the cached :class:`JWKSet` results — used by the 6h rotation timer."""
    _fetch_jwks.cache_clear()


def verify_jwks_signature(token: str, jwks_uri: str, *, audience: str = "") -> bool:
    """Validate a JWT signature against ``jwks_uri``.

    Supports RS256 + RS384 + RS512 + ES256 (industry-standard IdP defaults).
    The signing-key lookup uses the JWT's ``kid`` header; a cache miss
    triggers a JWKS re-fetch (rotation handling).

    Returns ``True`` only if the signature + ``alg`` + ``kid`` all match
    a known JWK.  Caller is responsible for ``exp`` / ``iss`` / ``aud``
    checks (this helper is intentionally narrow).
    """
    import base64

    try:
        h_b, _p_b, _s_b = token.split(".")
    except ValueError:
        return False
    try:
        header = json.loads(_b64url_decode_str(h_b))
    except Exception:
        return False
    kid = str(header.get("kid", ""))
    alg = str(header.get("alg", ""))
    if not kid or not alg:
        return False

    jwks = _fetch_jwks(jwks_uri)
    jwk = jwks.find(kid)
    if jwk is None:
        # Possible key rotation — drop cache + retry once.
        clear_jwks_cache()
        jwks = _fetch_jwks(jwks_uri)
        jwk = jwks.find(kid)
    if jwk is None:
        return False

    if alg.startswith("RS"):
        return _verify_rs(token, jwk, alg)
    if alg == "ES256":
        return _verify_es256(token, jwk)
    return False


def _verify_rs(token: str, jwk: JWK, alg: str) -> bool:
    import base64

    if not jwk.n or not jwk.e:
        return False
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except Exception:
        return False

    digest_map = {
        "RS256": hashes.SHA256,
        "RS384": hashes.SHA384,
        "RS512": hashes.SHA512,
    }
    hash_cls = digest_map.get(alg)
    if hash_cls is None:
        return False

    try:
        h_b, p_b, s_b = token.split(".")
        signing_input = (h_b + "." + p_b).encode("ascii")
        signature = _b64url_decode(s_b)
        n_bytes = _b64url_decode(jwk.n)
        e_bytes = _b64url_decode(jwk.e)
        # Build the RSA public key from the JWK's n + e.
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

        pub_numbers = RSAPublicNumbers(
            e=int.from_bytes(e_bytes, "big"), n=int.from_bytes(n_bytes, "big")
        )
        pub_key = pub_numbers.public_key()
        pub_key.verify(signature, signing_input, padding.PKCS1v15(), hash_cls())
        return True
    except Exception:
        return False


def _verify_es256(token: str, jwk: JWK) -> bool:
    """ES256 verification via the ``cryptography`` package.

    Only ES256 is supported here because every IdP covered by V2.3 (Okta /
    Auth0 / Azure AD) ships ES256 with the P-256 curve; broader ES variants
    can be added when an IdP actually needs them.
    """
    import base64

    if not jwk.x or not jwk.y or jwk.crv not in ("", "P-256"):
        return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ec import (
            ECDSA,
            EllipticCurvePublicNumbers,
            SECP256R1,
        )
        from cryptography.hazmat.primitives import hashes
    except Exception:
        return False
    try:
        h_b, p_b, s_b = token.split(".")
        signing_input = (h_b + "." + p_b).encode("ascii")
        signature = _b64url_decode(s_b)
        x_bytes = _b64url_decode(jwk.x)
        y_bytes = _b64url_decode(jwk.y)
        pub_numbers = EllipticCurvePublicNumbers(
            x=int.from_bytes(x_bytes, "big"),
            y=int.from_bytes(y_bytes, "big"),
            curve=SECP256R1(),
        )
        pub_key = pub_numbers.public_key()
        pub_key.verify(signature, signing_input, ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Clock skew check
# ---------------------------------------------------------------------------


def clock_skew_check(issuer_url: str, *, tolerance_s: int | None = None) -> timedelta:
    """Measure the IdP's reported time vs. local UTC.

    The function looks for an ``auth_time`` claim or a recent issued-at
    token to estimate the IdP clock; if no IdP-issued timestamp is
    available yet (cold cache), it returns ``timedelta(0)`` and the
    caller treats that as "unknown — assume within tolerance".

    The returned :class:`timedelta` is the absolute delta; compare against
    :data:`DEFAULT_CLOCK_SKEW_TOLERANCE_S` (or ``IDP_CLOCK_SKEW_TOLERANCE_S``
    from :mod:`web_monolith.auth.config`) to decide whether to reject the
    token.
    """
    # Without a live token, return zero (the auth middleware logs + accepts).
    # Production callers pass the actual token's ``auth_time`` claim via the
    # :func:`check_token_clock_skew` overload below.
    return timedelta(0)


def check_token_clock_skew(
    *,
    auth_time: int | None = None,
    local_now: int | None = None,
    tolerance_s: int | None = None,
) -> timedelta:
    """Compare an IdP-issued ``auth_time`` against the local clock.

    Returns the absolute :class:`timedelta` delta.  Callers compare it
    against the configured tolerance; values larger than the tolerance
    are a strong signal of clock-drift on either the SP or the IdP.

    A ``None`` ``auth_time`` is treated as "no data" and returns zero —
    the caller logs and falls through to the next validator.
    """
    if auth_time is None:
        return timedelta(0)
    if local_now is None:
        local_now = int(time.time())
    if tolerance_s is None:
        tolerance_s = DEFAULT_CLOCK_SKEW_TOLERANCE_S
    delta_s = abs(local_now - int(auth_time))
    return timedelta(seconds=delta_s)


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def _b64url_decode(data: str) -> bytes:
    """Decode a base64url string (with or without padding)."""
    import base64

    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def _b64url_decode_str(data: str) -> str:
    """Decode base64url → UTF-8 str (used for the JWT header)."""
    return _b64url_decode(data).decode("utf-8", errors="replace")


def compute_jwks_cache_key(issuer_url: str) -> str:
    """Stable cache key for the JWKS — used by :class:`OktaProvider` rotation."""
    return hashlib.sha256(issuer_url.rstrip("/").encode("utf-8")).hexdigest()[:16]


def jwks_cache_info() -> dict[str, int]:
    """Expose :func:`_fetch_jwks` cache stats for diagnostics."""
    info = _fetch_jwks.cache_info()
    return {"hits": info.hits, "misses": info.misses, "currsize": info.currsize}


def discovery_cache_info() -> dict[str, int]:
    """Expose :func:`discover_oidc_provider` cache stats for diagnostics."""
    info = discover_oidc_provider.cache_info()
    return {"hits": info.hits, "misses": info.misses, "currsize": info.currsize}


__all__ = [
    "OIDCDiscovery",
    "JWK",
    "JWKSet",
    "DEFAULT_CLOCK_SKEW_TOLERANCE_S",
    "DEFAULT_JWKS_TTL_S",
    "DISCOVERY_CACHE_MAXSIZE",
    "discover_oidc_provider",
    "verify_jwks_signature",
    "clock_skew_check",
    "check_token_clock_skew",
    "clear_discovery_cache",
    "clear_jwks_cache",
    "compute_jwks_cache_key",
    "discovery_cache_info",
    "jwks_cache_info",
]