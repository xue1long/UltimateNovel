// MobileBridge.swift — thin Swift facade for the Capacitor plugins
// the V2.3 mobile companion wires. Real builds import the
// `@capacitor/*` Swift packages; this stub mirrors the public API
// so the Tauri `invoke` channel can be exercised from the JS side
// without a macOS host.
//
// Reference: https://capacitorjs.com/docs/plugins/ios

import Foundation

/// Strongly-typed plugin descriptor mirroring
/// `crates/mobile/capacitor.rs::CapacitorPluginId`.
public enum CapacitorPlugin: String, CaseIterable {
    case camera
    case microphone
    case share
    case biometric
    case haptics

    /// `@capacitor/<name>` package identifier.
    public var package: String {
        switch self {
        case .camera: return "@capacitor/camera"
        case .microphone: return "@capacitor/microphone"
        case .share: return "@capacitor/share"
        case .biometric: return "@capacitor/biometric"
        case .haptics: return "@capacitor/haptics"
        }
    }
}

/// Result returned to JS when a bridge call succeeds. The V2.3
/// web-monolith `/mobile/api/v1/*` endpoints consume the same JSON
/// shape.
public struct BridgeResult: Codable {
    public let ok: Bool
    public let provider: String
    public let payload: [String: String]

    public init(ok: Bool, provider: String, payload: [String: String]) {
        self.ok = ok
        self.provider = provider
        self.payload = payload
    }
}

/// Stub invocation. Production builds call into the `@capacitor/*`
/// Swift APIs; this stub returns `ok: true` so JS unit tests pass
/// without an iOS toolchain.
public func mobileBridgeInvoke(
    plugin: CapacitorPlugin,
    method: String,
    args: [String: String]
) -> BridgeResult {
    return BridgeResult(
        ok: true,
        provider: "ios-stub",
        payload: [
            "plugin": plugin.rawValue,
            "method": method,
            "args": String(describing: args),
        ]
    )
}
