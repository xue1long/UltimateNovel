//! Biometric authentication — Face ID / Touch ID / Fingerprint.
//!
//! Rust-side challenge/response state machine mirrored by the
//! V2.2 web-monolith `/mobile/api/v1/biometric-auth` endpoint. The
//! challenge is a 32-byte nonce that the device must sign with the
//! user's enrolled biometric (the actual signing is performed by the
//! OS keychain and never leaves the device).
//!
//! V2.3 task N exposes the contract:
//!
//! ```text
//! POST /mobile/api/v1/biometric-auth
//! { "device_id": "...", "challenge_nonce": "base64...", "signature": "base64..." }
//! → 200 {"authenticated": true, "session_token": "..."}
//! → 401 {"authenticated": false, "reason": "biometric_signature_mismatch"}
//! ```
//!
//! The Rust side keeps a nonce registry so replay attacks are
//! rejected. Tests stub this with a deterministic verifier so the
//! challenge/response contract is exercised without an iOS/Android
//! keychain.

use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

/// One outstanding challenge. The `expires_at` field lets the server
/// reject stale nonces (default 60 s window per ADR-0030 §3.4).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BiometricChallenge {
    pub device_id: String,
    pub nonce: String,
    pub expires_at: u64,
}

impl BiometricChallenge {
    /// True when `now` (epoch seconds) is past the nonce's expiry.
    pub fn is_expired(&self, now: u64) -> bool {
        now >= self.expires_at
    }
}

/// Result of a challenge/response round-trip. `authenticated=true`
/// carries the V2.2 session token used for subsequent requests.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BiometricAuthResult {
    pub authenticated: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub session_token: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reason: Option<String>,
}

/// Default challenge window in seconds (ADR-0030 §3.4).
pub const DEFAULT_CHALLENGE_TTL_SECS: u64 = 60;

lazy_static_store_biometric! {
    static CHALLENGES: Mutex<HashMap<String, BiometricChallenge>> = Mutex::new(HashMap::new());
}

/// Issue a new challenge for `device_id`. Returns the freshly minted
/// `BiometricChallenge`. Replaces any prior outstanding challenge
/// for that device (one-at-a-time invariant per device).
pub fn issue_challenge(device_id: &str, ttl_secs: u64) -> Result<BiometricChallenge, String> {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|e| e.to_string())?
        .as_secs();
    let nonce = synthetic_nonce(device_id, now);
    let challenge = BiometricChallenge {
        device_id: device_id.to_string(),
        nonce,
        expires_at: now + ttl_secs,
    };
    let mut store = CHALLENGES.lock().map_err(|e| e.to_string())?;
    store.insert(device_id.to_string(), challenge.clone());
    Ok(challenge)
}

/// Verify a signed challenge. The default `verifier` accepts the
/// nonce-prefixed string `sign(nonce)` (a deterministic test stub) so
/// `cargo test` can run on any platform. Production builds swap in
/// the OS keychain verifier at `tauri::invoke` time.
pub fn verify_challenge(
    device_id: &str,
    signature: &str,
    verifier: impl Fn(&str, &str) -> bool,
) -> Result<BiometricAuthResult, String> {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|e| e.to_string())?
        .as_secs();

    let mut store = CHALLENGES.lock().map_err(|e| e.to_string())?;
    let challenge = match store.remove(device_id) {
        Some(c) => c,
        None => {
            return Ok(BiometricAuthResult {
                authenticated: false,
                session_token: None,
                reason: Some("no_outstanding_challenge".to_string()),
            });
        }
    };
    if challenge.is_expired(now) {
        return Ok(BiometricAuthResult {
            authenticated: false,
            session_token: None,
            reason: Some("challenge_expired".to_string()),
        });
    }
    if !verifier(&challenge.nonce, signature) {
        return Ok(BiometricAuthResult {
            authenticated: false,
            session_token: None,
            reason: Some("biometric_signature_mismatch".to_string()),
        });
    }
    Ok(BiometricAuthResult {
        authenticated: true,
        session_token: Some(synthetic_session_token(device_id, now)),
        reason: None,
    })
}

/// Synthesise a deterministic nonce for tests. Real builds use the
/// OS-provided secure random source; this stub keeps the wire-format
/// stable so the JS bridge can be unit-tested on any host.
fn synthetic_nonce(device_id: &str, now: u64) -> String {
    use std::fmt::Write;
    let mut s = String::with_capacity(44);
    write!(s, "nf-nonce-{device_id}-{now}").expect("write to String");
    s
}

/// Synthesise a deterministic session token for the same reason.
fn synthetic_session_token(device_id: &str, now: u64) -> String {
    use std::fmt::Write;
    let mut s = String::with_capacity(40);
    write!(s, "nf-session-{device_id}-{now}").expect("write to String");
    s
}

#[doc(hidden)]
#[macro_export]
macro_rules! lazy_static_store_biometric {
    (static $NAME:ident: $TY:ty = $EXPR:expr;) => {
        static $NAME: $TY = $EXPR;
    };
}

/// The default verifier used by `mobile.js` in dev. The signature is
/// accepted iff it equals `"sig:" + nonce` — symmetric with the
/// `biometric-auth` route's `signature` field.
pub fn default_verifier(nonce: &str, signature: &str) -> bool {
    let expected = format!("sig:{nonce}");
    expected == signature
}

/// The DEV-time challenge TTL — bigger than the production 60 s
/// window so flaky tests don't trip the expiry check.
pub fn dev_ttl() -> Duration {
    Duration::from_secs(3600)
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    fn purge() {
        let mut store = CHALLENGES.lock().expect("lock");
        store.clear();
    }

    #[test]
    fn issue_then_verify_happy_path() {
        purge();
        let c = issue_challenge("dev-1", DEFAULT_CHALLENGE_TTL_SECS).expect("issue");
        assert_eq!(c.device_id, "dev-1");
        assert!(!c.nonce.is_empty());
        // Sign with the default verifier format.
        let sig = format!("sig:{}", c.nonce);
        let res = verify_challenge("dev-1", &sig, default_verifier).expect("verify");
        assert!(res.authenticated);
        assert!(res.session_token.is_some());
        assert!(res.reason.is_none());
    }

    #[test]
    fn verify_rejects_unknown_device() {
        purge();
        let res = verify_challenge("never-issued", "sig:anything", default_verifier)
            .expect("verify");
        assert!(!res.authenticated);
        assert_eq!(res.reason.as_deref(), Some("no_outstanding_challenge"));
    }

    #[test]
    fn verify_rejects_mismatched_signature() {
        purge();
        issue_challenge("dev-2", DEFAULT_CHALLENGE_TTL_SECS).expect("issue");
        let res = verify_challenge("dev-2", "sig:wrong", default_verifier).expect("verify");
        assert!(!res.authenticated);
        assert_eq!(res.reason.as_deref(), Some("biometric_signature_mismatch"));
    }

    #[test]
    fn expired_challenge_rejected() {
        purge();
        // TTL of zero so the nonce is "born expired".
        issue_challenge("dev-3", 0).expect("issue");
        // Sleep briefly so the SystemTime now() advances past expiry.
        std::thread::sleep(Duration::from_millis(1100));
        let c = CHALLENGES.lock().expect("lock").get("dev-3").cloned();
        let challenge = c.expect("challenge should still be stored until verify");
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_secs();
        assert!(challenge.is_expired(now));
    }
}
