//! Capacitor plugin bridge — minimal Rust side of the native bridge.
//!
//! The actual Capacitor runtime lives in the JS layer
//! (`@capacitor/core` + the per-API plugins). The Rust side just
//! forwards the request into the V2.2 web-monolith `/mobile/api/v1/*`
//! endpoints so the companion doesn't need a parallel server.
//!
//! V2.3 subagent N exposes five plugin descriptors:
//!
//! | Plugin       | JS package                    | Native API               |
//! |--------------|-------------------------------|--------------------------|
//! | Camera       | `@capacitor/camera`           | AVFoundation / Camera2   |
//! | Microphone   | `@capacitor/microphone`       | AVFoundation / MediaRec. |
//! | Share        | `@capacitor/share`            | UIActivityView / Intent  |
//! | Biometric    | `@capacitor/biometric`        | LAContext / BiometricPrompt |
//! | Haptics      | `@capacitor/haptics`          | UIImpactFeedback / Vibrator |
//!
//! Each descriptor is JSON-serialisable; the JS bridge looks up the
//! matching `@capacitor/*` plugin via the runtime's plugin registry.
//! The Rust struct holds no plugin state itself — the plugin
//! lifecycle is owned by Capacitor on the JS side.

use serde::{Deserialize, Serialize};

/// Stable identifier for one of the five wired Capacitor plugins.
/// `serde(rename_all = "lowercase")` so the wire-format matches the
/// JS-side `@capacitor/<name>` package.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum CapacitorPluginId {
    Camera,
    Microphone,
    Share,
    Biometric,
    Haptics,
}

impl CapacitorPluginId {
    /// JS-side package name.
    pub fn package(&self) -> &'static str {
        match self {
            CapacitorPluginId::Camera => "@capacitor/camera",
            CapacitorPluginId::Microphone => "@capacitor/microphone",
            CapacitorPluginId::Share => "@capacitor/share",
            CapacitorPluginId::Biometric => "@capacitor/biometric",
            CapacitorPluginId::Haptics => "@capacitor/haptics",
        }
    }

    /// Native API that backs the plugin on mobile (informational —
    /// the actual call is dispatched by `@capacitor/*`).
    pub fn native_api(&self) -> &'static str {
        match self {
            CapacitorPluginId::Camera => "AVCaptureSession",
            CapacitorPluginId::Microphone => "AVAudioRecorder",
            CapacitorPluginId::Share => "UIActivityViewController",
            CapacitorPluginId::Biometric => "LAContext",
            CapacitorPluginId::Haptics => "UIImpactFeedbackGenerator",
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            CapacitorPluginId::Camera => "camera",
            CapacitorPluginId::Microphone => "microphone",
            CapacitorPluginId::Share => "share",
            CapacitorPluginId::Biometric => "biometric",
            CapacitorPluginId::Haptics => "haptics",
        }
    }
}

/// One row in the Capacitor plugin compatibility matrix (see
/// `docs/deployment.md` Path I). Captures whether the plugin is
/// available on iOS, Android, and the desktop browser fallback so the
/// UI can decide to show / hide the entry.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CapacitorPluginSpec {
    pub id: CapacitorPluginId,
    pub package: String,
    pub ios: PluginPlatformSupport,
    pub android: PluginPlatformSupport,
    pub web_fallback: PluginPlatformSupport,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PluginPlatformSupport {
    /// Plugin's native API is fully wired.
    Native,
    /// Browser-only polyfill (e.g. `getUserMedia` for the camera).
    WebPolyfill,
    /// Plugin is wired but cannot operate on this platform.
    Unavailable,
}

/// All five capacitor plugins, in stable order. The compatibility
/// matrix here is the source of truth for `docs/deployment.md` Path I.
pub const CAPACITOR_PLUGINS: &[CapacitorPluginSpec] = &[
    CapacitorPluginSpec {
        id: CapacitorPluginId::Camera,
        package: "@capacitor/camera",
        ios: PluginPlatformSupport::Native,
        android: PluginPlatformSupport::Native,
        web_fallback: PluginPlatformSupport::WebPolyfill,
    },
    CapacitorPluginSpec {
        id: CapacitorPluginId::Microphone,
        package: "@capacitor/microphone",
        ios: PluginPlatformSupport::Native,
        android: PluginPlatformSupport::Native,
        web_fallback: PluginPlatformSupport::WebPolyfill,
    },
    CapacitorPluginSpec {
        id: CapacitorPluginId::Share,
        package: "@capacitor/share",
        ios: PluginPlatformSupport::Native,
        android: PluginPlatformSupport::Native,
        web_fallback: PluginPlatformSupport::WebPolyfill,
    },
    CapacitorPluginSpec {
        id: CapacitorPluginId::Biometric,
        package: "@capacitor/biometric",
        ios: PluginPlatformSupport::Native,
        android: PluginPlatformSupport::Native,
        web_fallback: PluginPlatformSupport::Unavailable,
    },
    CapacitorPluginSpec {
        id: CapacitorPluginId::Haptics,
        package: "@capacitor/haptics",
        ios: PluginPlatformSupport::Native,
        android: PluginPlatformSupport::Native,
        web_fallback: PluginPlatformSupport::Unavailable,
    },
];

/// Returns the spec for the given plugin, or `None` if the id is
/// not in the matrix. Used by `mobile.js` to render the bridge table.
pub fn plugin_spec(id: CapacitorPluginId) -> Option<&'static CapacitorPluginSpec> {
    CAPACITOR_PLUGINS.iter().find(|p| p.id == id)
}

/// Total number of wires plugins — handy for assertions in tests.
pub const fn plugin_count() -> usize {
    CAPACITOR_PLUGINS.len()
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    #[test]
    fn capacitor_plugin_matrix_has_five_entries() {
        assert_eq!(plugin_count(), 5);
    }

    #[test]
    fn every_plugin_has_unique_id_and_unique_package() {
        let mut ids: Vec<_> = CAPACITOR_PLUGINS.iter().map(|p| p.id).collect();
        ids.sort_by_key(|i| i.as_str());
        let mut deduped = ids.clone();
        deduped.dedup();
        assert_eq!(ids.len(), deduped.len(), "duplicate plugin id");

        let mut pkgs: Vec<_> = CAPACITOR_PLUGINS.iter().map(|p| p.package.clone()).collect();
        pkgs.sort();
        pkgs.dedup();
        assert_eq!(pkgs.len(), CAPACITOR_PLUGINS.len(), "duplicate package");
    }

    #[test]
    fn biometric_and_haptics_have_no_web_fallback() {
        for id in [
            CapacitorPluginId::Biometric,
            CapacitorPluginId::Haptics,
        ] {
            let s = plugin_spec(id).expect("plugin must exist");
            assert_eq!(
                s.web_fallback,
                PluginPlatformSupport::Unavailable,
                "{:?} should have no web fallback",
                id
            );
        }
    }

    #[test]
    fn plugin_package_matches_capacitor_naming() {
        let pkg = CapacitorPluginId::Camera.package();
        assert_eq!(pkg, "@capacitor/camera");
    }
}
