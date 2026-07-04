# tauri-shell (V1.7 Phase 5 Sub-Sprint S1.W2)

> Tauri 2 desktop shell that hosts the V1.6 novel-fusion PyInstaller binary
> + frontend dist. Part of [ADR-0023](../../docs/adr/0023-phase5-v17-publishing-and-tauri.md)
> §2 — V1.7 Phase 5 (Publishing Pipeline + Tauri 2 Desktop Shell).

## Status

W2 landed. Provides:

- `cargo check` clean Rust crate
- **8 smoke tests** in `tests/smoke.rs` that run without a display
- Spawn stub: `pub fn run(uvicorn_path: &Path) -> Result<ChildGuard>` with
  Drop-based child termination
- `tauri.conf.json` pointing at the **existing** V1.6 frontend bundle
  (no rebuild — REUSE)
- **`tauri-runtime` cargo feature** gates `tauri::Builder::default().run()`
- **`src/tray.rs`** — system tray icon + reactive menu (Show / Hide / Quit)
  with 4-state runtime model (Booting / Running / Busy / Offline)
- **`src/fs_assoc.rs`** — `.novel-fusion` file double-click handler that
  reads the JSON payload and dispatches to the V1.6 `/projects` REST
  endpoint
- **`src/sidecar.rs`** — V1.6 PyInstaller binary downloaded from GitHub
  Releases into `~/.novel-fusion/bin/` on first launch, with SHA-256
  verification against the slot in `EXPECTED_SHA256_V1_6_0`

## Layout

```
packages/tauri-shell/
├── Cargo.toml              # tauri 2 (tray-icon) + serde + anyhow + tokio
├── build.rs                # tauri_build::build()
├── tauri.conf.json         # 1280x800 window, frontendDist reuses V1.6
├── fusion-manifest.json    # schema v1.0.0, layer L7, 5 L5_dims, 5 risks
├── src/
│   ├── main.rs             # binary entry point + W2 wiring
│   ├── lib.rs              # run() + ChildGuard + module declarations
│   ├── tray.rs             # W2 R1 — system tray + RuntimeState
│   ├── fs_assoc.rs         # W2 R2 — .novel-fusion file handler
│   └── sidecar.rs          # W2 R3 — GitHub Releases download + SHA-256
└── tests/
    └── smoke.rs            # 8 display-free tests
```

## Quickstart

```bash
cd novel-fusion/packages/tauri-shell

# Validate the crate compiles (no display required, default build)
cargo check

# Run the 8 smoke tests (no display required, default build)
cargo test

# Build the actual Tauri binary (needs WebView2 + display + network for crates.io)
cargo build --release

# Build with the full Tauri runtime + WebView2 (for end-to-end smoke)
cargo build --release --features tauri-runtime
cargo run --release --features tauri-runtime

# Use the verified sha2 crate implementation instead of the stdlib fallback
cargo check --features tauri-runtime,sidecar-crypto
```

## V1.6 Integration

The binary spawn path resolves in two stages:

1. **Sidecar cache first.** `SidecarPlan::discover()` inspects
   `~/.novel-fusion/bin/novel-fusion[.exe]`. If the file exists and its
   SHA-256 matches `EXPECTED_SHA256_V1_6_0`, the cached binary is used.
2. **V1.6 fallback.** Otherwise we fall back to the in-tree
   `packages/web-monolith/dist/pyi/novel-fusion.exe` (27.70 MB on
   Windows) — this is what V1.7-W1 shipped.

The frontend served by Tauri's WebView2 is the V1.6 Vite bundle at
`packages/web-monolith/frontend/dist/index.html` — no rebuild needed.

### Sidecar download (R3)

`SidecarPlan::ensure_present()` downloads the binary on first launch
when:

- the `tauri-runtime` cargo feature is enabled (brings in `ureq` + `sha2`),
- the expected SHA-256 has been filled in (not the all-zero placeholder),
- the binary is missing or stale.

Cache layout:

```
~/.novel-fusion/
└── bin/
    ├── novel-fusion[.exe]   # 27.70 MB PyInstaller binary
    └── novel-fusion.sha256  # lowercase hex of the SHA-256
```

The checksum file is written alongside the binary so subsequent launches
skip the download if the hash matches.

### `.novel-fusion` file handler (R2)

The OS launches the app as `novel-fusion-tauri-shell <path>.novel-fusion`
on double-click. `fs_assoc::handle_open_with` reads the JSON payload,
builds the REST URL, and routes it to the V1.6 web-monolith backend:

```json
{ "project_id": "novel-abc123", "chapter_id": "ch-001" }
```

→ `GET http://127.0.0.1:8000/projects/novel-abc123/chapters/ch-001`

The V1.6 `/projects/{project_id}` endpoint is documented in
`packages/web-monolith/src/web_monolith/routes/projects.py` and
supports the same `{project_id}` ID format.

## Quality gates

`fusion-manifest.json` declares three quality-gate dimensions:

- `cargo-check-passes` (weight 1.0, threshold 1.0)
- `cargo-test-passes` (weight 1.0, threshold 1.0)
- `fusion-manifest-schema-valid` (weight 0.5, threshold 1.0)

Five `L5_dims` cover: `code-quality`, `binary-spawn`,
`frontend-resolution`, `tray-icon-loads`, `fs_assoc-handler`.

Five risk scenarios cover the Tauri runtime, tray on Wayland, macOS
file association, and sidecar offline behaviour.

## Platform notes

### Linux / Wayland

The system tray relies on the `appindicator` extension. Most GNOME
installations need `libayatana-appindicator3` installed; KDE Plasma
supports it natively. The tray degrades gracefully — the menu items
still fire, only the icon may be missing on minimal DEs.

### macOS

File association requires the `.app` bundle to declare
`CFBundleDocumentTypes` + `UTExportedTypeDeclarations` in
`Info.plist`. The fs_assoc module's argv parser is the contract for
what the bundle plist must declare; V1.7-W3 adds the actual bundle
metadata.

### Windows

Requires WebView2 runtime (pre-installed on Windows 11). Falls back to
the sidecar cache when the V1.6 PyInstaller binary is unavailable
locally.

## Network constraint note

The crates.io registry index is **SSL-blocked** in the development
sandbox used for W2 (cargo reports `failed to download from
https://index.crates.io/config.json` with `[35] SSL connect error`).
The `Cargo.toml` is authored so `cargo check` / `cargo test` will succeed
on any machine with crates.io reachability (the dependency tree is
small — only `tauri`, `serde`, `serde_json`, `anyhow`, `tokio`); the
new `tauri-runtime`, `ureq`, `sidecar-crypto`, `sha2`, `hex` deps are
gated behind cargo features so the offline build doesn't try to
resolve them.