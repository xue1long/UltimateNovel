//! Push notifications — APNs (iOS) + FCM (Android) token registry.
//!
//! The Rust side holds an in-memory token registry (`TOKEN_STORE`) so
//! `register_token` / `unregister_token` can be exercised under
//! `cargo test` without a real push backend. The V2.2 web-monolith
//! `/mobile/api/v1/push-token` endpoint accepts the same shape and
//! writes to its own SQLite store (the canonical record); this
//! in-memory map mirrors the most-recently-seen tokens so the Tauri
//! runtime can fast-path messages to the right endpoint.
//!
//! V2.3 task N exposes three handlers:
//!
//! - `register_token` — store the device's APNs / FCM token
//! - `unregister_token` — drop a previously registered token
//! - `list_tokens` — audit endpoint used by tests + the V2.3
//!   observability dashboards

use std::collections::HashMap;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};

/// One registered device push token. The `provider` enum is the
/// discriminator that picks APNs vs FCM when dispatching.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PushToken {
    pub device_id: String,
    pub provider: PushProvider,
    pub token: String,
    pub topic: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum PushProvider {
    /// Apple Push Notification service — iOS / iPadOS.
    Apns,
    /// Firebase Cloud Messaging — Android.
    Fcm,
}

impl PushProvider {
    pub fn as_str(&self) -> &'static str {
        match self {
            PushProvider::Apns => "apns",
            PushProvider::Fcm => "fcm",
        }
    }
}

lazy_static_store! {
    static TOKEN_STORE: Mutex<HashMap<String, PushToken>> = Mutex::new(HashMap::new());
}

/// Register (or update) a token. Returns the prior token if it
/// existed so the caller can audit the rotation.
pub fn register_token(token: PushToken) -> Result<Option<PushToken>, String> {
    let mut store = TOKEN_STORE.lock().map_err(|e| e.to_string())?;
    let prior = store.insert(token.device_id.clone(), token.clone());
    Ok(prior)
}

/// Remove a previously registered token. Returns `true` if the
/// device was registered, `false` otherwise.
pub fn unregister_token(device_id: &str) -> Result<bool, String> {
    let mut store = TOKEN_STORE.lock().map_err(|e| e.to_string())?;
    Ok(store.remove(device_id).is_some())
}

/// Snapshot the registry as a `Vec`. Used by the audit tests + the
/// V2.3 observability dashboards.
pub fn list_tokens() -> Result<Vec<PushToken>, String> {
    let store = TOKEN_STORE.lock().map_err(|e| e.to_string())?;
    Ok(store.values().cloned().collect())
}

/// Reset the registry. Only exposed so tests can isolate themselves
/// from other tests in the same process.
pub fn clear_tokens() -> Result<(), String> {
    let mut store = TOKEN_STORE.lock().map_err(|e| e.to_string())?;
    store.clear();
    Ok(())
}

/// Tiny `lazy_static!`-style macro without pulling in `lazy_static`
/// or `once_cell` crates. A test-only `Mutex` is sufficient because
/// `cargo test` runs the handlers serially per binary and the
/// production deployment uses the V2.2 web-monolith SQLite store
/// (the in-memory map is just a fast-path cache).
#[doc(hidden)]
#[macro_export]
macro_rules! lazy_static_store {
    (static $NAME:ident: $TY:ty = $EXPR:expr;) => {
        static $NAME: $TY = $EXPR;
    };
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    fn make_token(device_id: &str, provider: PushProvider) -> PushToken {
        PushToken {
            device_id: device_id.to_string(),
            provider,
            token: format!("token-for-{device_id}"),
            topic: "studio.skill-evolution.novel-fusion".to_string(),
        }
    }

    #[test]
    fn register_and_list_tokens() {
        clear_tokens().expect("clear");
        let t = make_token("ios-A", PushProvider::Apns);
        let prior = register_token(t.clone()).expect("register");
        assert!(prior.is_none(), "first registration has no prior");

        let updated = make_token("ios-A", PushProvider::Apns);
        let prior2 = register_token(updated.clone()).expect("register again");
        assert_eq!(prior2, Some(t), "second registration returns prior");

        let listed = list_tokens().expect("list");
        assert_eq!(listed.len(), 1, "deduplicated by device_id");
        assert_eq!(listed[0].device_id, "ios-A");
        assert_eq!(listed[0], updated);
        clear_tokens().ok();
    }

    #[test]
    fn unregister_returns_true_only_if_present() {
        clear_tokens().expect("clear");
        register_token(make_token("droid-1", PushProvider::Fcm)).expect("register");
        assert!(unregister_token("droid-1").expect("unregister"));
        assert!(!unregister_token("droid-1").expect("unregister second"));
        assert_eq!(list_tokens().expect("list").len(), 0);
        clear_tokens().ok();
    }

    #[test]
    fn provider_as_str() {
        assert_eq!(PushProvider::Apns.as_str(), "apns");
        assert_eq!(PushProvider::Fcm.as_str(), "fcm");
    }
}
