//! Mobile companion shell — iOS + Android entry points.
//!
//! V2.3 task N — Tauri 2 mobile companion. The Tauri shell on iOS/Android
//! runs the SAME V2.2 web-monolith `frontend/dist` bundle (via the
//! `mobile` Tauri window in `tauri.conf.json`) and exposes a thin
//! bridge so the JavaScript side can call native APIs through
//! `tauri::invoke` rather than depending on a separate Capacitor
//! instance.
//!
//! Cross-platform guards:
//!
//! - `#[cfg(target_os = "ios")]`     — iOS-specific entry points
//! - `#[cfg(target_os = "android")]` — Android-specific entry points
//! - No cfg                        — common types + the `Platform` enum
//!
//! The companion relies on three sub-modules:
//!
//! - [`capacitor`]    — wire-up for Capacitor plugin bridge (camera,
//!                      microphone, share, biometric, haptics)
//! - [`push_notifications`] — FCM (Android) + APNs (iOS)
//! - [`biometric`]    — Face ID / Touch ID / Fingerprint challenge-response
//!
//! Tests live in `tests/mobile_smoke.rs` (display-free; they exercise
//! the dispatch logic without an iOS/Android toolchain).

pub mod capacitor;
pub mod push_notifications;
pub mod biometric;

use serde::{Deserialize, Serialize};

/// Platform detected at runtime. The Tauri shell picks this up via
/// `mobile::detect_platform()` on first launch and dispatches to the
/// matching native bridge.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Platform {
    /// iOS (iPhone / iPad). Uses APNs and the iOS Biometry API.
    Ios,
    /// Android (phone / tablet). Uses FCM and FingerprintManager.
    Android,
    /// Linux / macOS / Windows desktop — the V1.7 S1 shell. Mobile
    /// APIs are NO-OP stubs when running off-device.
    Desktop,
}

impl Platform {
    /// Detect the current platform from `cfg!(target_os = ...)`. Used
    /// by the test harness and by `main.rs` to pick the right bridge
    /// initialisation sequence.
    pub fn detect() -> Self {
        if cfg!(target_os = "ios") {
            Platform::Ios
        } else if cfg!(target_os = "android") {
            Platform::Android
        } else {
            Platform::Desktop
        }
    }

    /// Stable lowercase identifier (matches the Tauri / Capacitor
    /// convention so JS code can do `if (platform === 'ios')`).
    pub fn as_str(&self) -> &'static str {
        match self {
            Platform::Ios => "ios",
            Platform::Android => "android",
            Platform::Desktop => "desktop",
        }
    }

    /// True when running on iOS or Android (i.e. when push/biometric
    /// APIs are real rather than no-op stubs).
    pub fn is_mobile(&self) -> bool {
        matches!(self, Platform::Ios | Platform::Android)
    }
}

impl Default for Platform {
    fn default() -> Self {
        Platform::detect()
    }
}

/// State shared by every mobile command handler. The Tauri runtime
/// (when present) builds this once in the `setup` callback and
/// clones cheap fields (`platform`) into each `invoke` call.
#[derive(Debug, Clone)]
pub struct MobileShell {
    pub platform: Platform,
    pub app_version: String,
}

impl MobileShell {
    /// Create a shell pinned to the current platform + the V2.3 app
    /// version (`0.2.0-frame` per `Cargo.toml`).
    pub fn new() -> Self {
        Self {
            platform: Platform::detect(),
            app_version: env!("CARGO_PKG_VERSION", "0.2.0-frame").to_string(),
        }
    }

    /// Identify string for logs + audit. Mirrors the V1.7 S1 tray
    /// label so the desktop + mobile shells stay discoverable in one
    /// grep.
    pub fn signature(&self) -> String {
        format!("novel-fusion {} ({})", self.app_version, self.platform.as_str())
    }
}

impl Default for MobileShell {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    #[test]
    fn platform_detect_matches_cfg() {
        let p = Platform::detect();
        if cfg!(target_os = "ios") {
            assert_eq!(p, Platform::Ios);
        } else if cfg!(target_os = "android") {
            assert_eq!(p, Platform::Android);
        } else {
            assert_eq!(p, Platform::Desktop);
        }
    }

    #[test]
    fn platform_as_str_lowercase() {
        assert_eq!(Platform::Ios.as_str(), "ios");
        assert_eq!(Platform::Android.as_str(), "android");
        assert_eq!(Platform::Desktop.as_str(), "desktop");
    }

    #[test]
    fn platform_is_mobile_only_for_ios_android() {
        assert!(Platform::Ios.is_mobile());
        assert!(Platform::Android.is_mobile());
        assert!(!Platform::Desktop.is_mobile());
    }

    #[test]
    fn mobile_shell_signature_contains_version_and_platform() {
        let shell = MobileShell::new();
        let sig = shell.signature();
        assert!(sig.contains(shell.app_version.as_str()), "sig={sig}");
        assert!(sig.contains(shell.platform.as_str()), "sig={sig}");
    }
}
