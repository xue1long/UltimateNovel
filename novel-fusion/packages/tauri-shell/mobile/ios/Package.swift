// swift-tools-version:5.7
//
// Package.swift — iOS entry stub for the novel-fusion Tauri 2 mobile
// companion (V2.3 task N).
//
// The full Capacitor / Tauri iOS build runs through
// `npx cap add ios` which generates `ios/App/` from the Capacitor
// template. Until that runs (V2.3 ships the stub + manifest only; the
// actual Xcode toolchain requires a macOS host), this Package.swift
// declares the minimal SwiftPM manifest so the iOS product exists
// and can be referenced from CI scripts and `docs/deployment.md`.
//
// References:
//   - Capacitor iOS docs: https://capacitorjs.com/docs/ios
//   - Tauri Mobile:       https://v2.tauri.app/start/migrate/from-v1/
//
// Real builds are produced by:
//   1. `npm install @capacitor/core @capacitor/ios`
//   2. `npx cap add ios`
//   3. `npx cap copy ios`
//   4. Open `ios/App/App.xcodeproj` in Xcode.
// This stub is intentionally inert on non-iOS hosts (the SwiftPM
// compiler is macOS / Xcode-only).

import PackageDescription

let package = Package(
    name: "novel-fusion-tauri-mobile",
    platforms: [
        .iOS("14.0"),
    ],
    products: [
        .library(
            name: "NovelFusionMobileCore",
            targets: ["NovelFusionMobileCore"]
        ),
    ],
    targets: [
        .target(
            name: "NovelFusionMobileCore",
            path: "Sources/NovelFusionMobileCore",
            resources: []
        ),
    ],
    swiftLanguageVersions: [.v5]
)
