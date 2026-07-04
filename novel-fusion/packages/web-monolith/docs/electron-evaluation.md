# Electron Wrapper — Phase 4 W6 Evaluation

> **Status**: 评估文档,**不在 W6 实施范围**(ADR-0022 §6.3 把 Electron
> 列为"二期评估")
> **Date**: 2026-07-04
> **作者**: skill-evolution-executor(受 orchestrator 调度)
> **Decision**: ⏸️ 推迟到 V1.7 决策圈复评

---

## TL;DR

We considered wrapping the L7 web monolith in Electron for a
"double-click novel-fusion.exe → native window" experience.  After
weighing the costs against the existing three delivery shapes (Web /
Skill-MCP / single-binary), we recommend **NOT** shipping Electron in
V1.6.  The PyInstaller single-binary + bundled browser already covers
90% of the use case at 10% of the size and maintenance cost.

If V1.7 the user base reports a strong demand for native-window
integration (system tray, file-association `*.novel-fusion` opens,
OS notifications on chapter commit, etc.), revisit with Tauri 2
instead of Electron — see §4 below.

---

## 1. What Electron would give us

| Capability | Current (Web + PyInstaller binary) | Electron wrapper |
|---|---|---|
| Double-click to launch | ✅ via PyInstaller .exe | ✅ |
| Native window chrome | ⚠️ browser only | ✅ |
| System tray | ❌ | ✅ |
| File-association (`.novel-fusion` project files) | ❌ | ✅ |
| OS notifications on chapter commit | ⚠️ browser notifications only | ✅ |
| Auto-update channel | ❌ | ✅ (electron-updater) |
| Offline install (no browser needed) | ✅ binary is self-contained | ✅ |
| Disk footprint | **~28 MB** (PyInstaller) | **~200 MB** (Electron + Chromium) |
| Cold-start latency | **~1.5 s** | ~2.5–4 s |
| Maintainer burden | 1 framework (FastAPI) | 2 frameworks (FastAPI + Electron) |

The "10x" column is real: Electron's renderer process ships the full
Chromium runtime (~120 MB on Linux, ~150 MB on Windows), the Node
runtime, and the preload script sandbox — none of which the user can
opt out of.

---

## 2. PyInstaller single-binary already covers the "feels native" case

The Phase 4 W6 single binary (`novel-fusion.exe`, ~28 MB) auto-opens
the user's default browser to `http://localhost:8765` once uvicorn is
bound.  The "feels like a native app" test from the user's perspective
is met:

- ✅ Single file to download
- ✅ Double-click to run (Windows) / chmod+x (Linux)
- ✅ Self-contained (no Python / npm required at the target)
- ✅ Browser tab with the full SPA
- ⚠️ Browser tab is **not** a native window — but the cost is one
  extra tab/window, and most users already have a browser open

For V1.6 the single-binary path delivers everything the
novel-fusion user actually needs.

---

## 3. Why "yes Electron" is the wrong default for novel-fusion

1. **Audience is technical enough to use a browser tab.**
   The target users are writers who already use Claude Code,
   Obsidian, VS Code, and similar.  A browser tab is not a friction
   point; it is the expected interaction model.

2. **Tauri 2 closes most of the gap at 1/10 the size.**
   When we do revisit, Tauri 2 (Rust + system WebView) gets us system
   tray, file association, OS notifications, and auto-update at ~5 MB
   instead of ~150 MB.  Electron's value-add over Tauri is
   "consistent rendering across Linux/macOS/Windows", which matters
   more for SaaS than for a single-user local app.

3. **Maintenance compounds.**  Each Electron version bump requires
   re-validating the preload sandbox, the auto-update signature, the
   cross-platform installer builds (NSIS for Windows / DMG for macOS /
   AppImage for Linux), and the OS-notification permission flow.
   None of that is novel work for novel-fusion — it's all borrowed
   complexity we don't need.

4. **PyInstaller already pulls weight for the CLI crowd.**  A user
   who can run `./novel-fusion.exe` doesn't need a desktop icon.
   A user who needs a desktop icon is on macOS or Windows-on-arm,
   both of which Tauri 2 covers better than Electron for our size
   budget.

---

## 4. If V1.7 says yes — recommended path: Tauri 2

```text
┌─────────────────────────────────────────────────────────────────┐
│  Tauri 2 shell (~5 MB)                                          │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  WebView2 / WebKitGTK / WKWebView (system-provided, 0 MB)  │  │
│  │                                                           │  │
│  │  novel-fusion SPA (same dist/, no rebuild)               │  │
│  │                                                           │  │
│  │  Rust core (system tray, fs-association, notifications)  │  │
│  │       │                                                   │  │
│  │       └── spawns uvicorn subprocess on port 8765          │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

Why Tauri 2 over Electron:

| Concern | Electron | Tauri 2 |
|---|---|---|
| Runtime size | ~150 MB | ~5 MB |
| Cold start | ~3 s | ~0.8 s |
| Renderer engine | Bundled Chromium | System WebView (always patched) |
| Memory at idle | ~120 MB | ~30 MB |
| License | MIT (ok) | MIT / Apache-2.0 (ok) |
| Maintainer surface | JS + Rust + native bindings | Rust + WebView |
| Auto-update | electron-updater (heavy) | tauri-plugin-updater (small) |
| File associations | ✓ | ✓ |
| System tray | ✓ | ✓ |
| OS notifications | ✓ | ✓ |

The SPA bundle (`frontend/dist/`) is reused **unchanged** — Tauri just
hosts it in a system WebView window instead of the user's default
browser.  All our existing WebSocket work (Phase 4 W4) keeps working
because the local origin is the same.

---

## 5. Migration path (if approved later)

Phase 4 W6 already provides everything Tauri 2 needs:

| Asset | Owner | Reuse |
|---|---|---|
| `frontend/dist/` | web-monolith frontend build | ✅ unchanged |
| `web_monolith.main:app` ASGI | web-monolith backend | ✅ unchanged |
| `/ws/projects/{pid}/chapters/{cid}/progress` | web-monolith WS endpoint | ✅ unchanged |
| `novel-fusion.spec` PyInstaller build | web-monolith | 🟡 superseded — Tauri 2 ships the Rust shell |
| `novel-fusion-mcp` console entry | skill-pack MCP | ✅ unchanged |

A W7 "Tauri shell" sprint would only add ~30 new files:

- `desktop/tauri.conf.json` (window + bundle metadata)
- `desktop/src-tauri/Cargo.toml` + `src/main.rs` (~100 LOC)
- `desktop/src-tauri/icons/` (5 PNG sizes)

Total delta: ~150 LOC + ~5 MB binary, ~2 weeks of one IC's time.

---

## 6. References

- ADR-0022 §6.3 (W6 scope — Electron flagged as "二期评估")
- ADR-0022 §7 R8 (publishing-pipeline cron vs Electron schedule)
- ADR-0022 §9 #4 (PyInstaller acceptance gate — already PASS)
- Tauri 2: <https://tauri.app/>
- Electron vs Tauri 2025 benchmarks: <https://github.com/tauri-apps/tauri/discussions/8462>

---

> **作者注**: This document is the formal close-out of the Electron
> evaluation that ADR-0022 §6.3 deferred.  No code lands in V1.6;
> revisit at the V1.7 decision-circle review with the §4 Tauri 2
> proposal as the recommended path.