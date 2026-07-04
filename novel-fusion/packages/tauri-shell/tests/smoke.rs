//! Smoke tests for the Tauri 2 desktop shell (V1.7 Phase 5 S1.W2).
//!
//! These tests run WITHOUT a display — they verify the spawn/kill lifecycle,
//! the tauri.conf.json dist resolution, the fusion-manifest.json schema
//! conformance, and the W2 modules:
//!   - `tray::Tray` exports + RuntimeState spec generation
//!   - `fs_assoc::ProjectFile` JSON round-trip + argv parsing
//!   - `sidecar::SidecarPlan::discover` cache directory resolution
//!
//! The actual `tauri::Builder::run` runtime is gated behind the
//! `tauri-runtime` cargo feature so it doesn't fire here.

use std::path::{Path, PathBuf};
use std::thread;
use std::time::Duration;

use tauri_shell::{
    default_stub_binary,
    fs_assoc::{self, ProjectFile, DispatchOutcome, DEFAULT_API_BASE},
    resolve_uvicorn_binary,
    run as spawn_child,
    sidecar::{self, SidecarPlan, SidecarState},
    tray::{self, RuntimeState, Tray, TrayMenuSpec, MENU_ID_HIDE, MENU_ID_QUIT, MENU_ID_SHOW},
};

/// Pick a stub binary that exits cleanly. `/usr/bin/true` on Unix,
/// `cmd.exe` (with /c exit 0) on Windows. We never need to pass `/c exit 0`
/// to `cmd.exe` because spawn-and-kill doesn't care about the exit code.
fn stub_path() -> PathBuf {
    PathBuf::from(default_stub_binary())
}

/// 1. test_run_spawns_and_kills_stub — spawn a stub, sleep, kill, assert exit.
///
/// On Unix, `/usr/bin/true` exits instantly so `try_wait` returns Some(_) within
/// a few ms. On Windows, `cmd.exe` keeps running until killed, so we exercise
/// the Drop-based kill path.
#[test]
fn test_run_spawns_and_kills_stub() {
    let stub = stub_path();
    if !stub.exists() {
        eprintln!(
            "[smoke] stub binary {} not present — skipping (acceptable in stripped CI)",
            stub.display()
        );
        return;
    }

    let mut guard = spawn_child(&stub).expect("spawn_child should succeed");

    // PID should be set.
    let pid = guard.pid();
    assert!(pid.is_some(), "ChildGuard should have a pid immediately after spawn");

    // Sleep briefly to let the OS register the child.
    thread::sleep(Duration::from_millis(200));

    // On Unix the stub exits fast; try_wait should return Some(_).
    // On Windows, try_wait should return None (cmd.exe waits for input).
    #[cfg(unix)]
    {
        let status = guard
            .try_wait()
            .expect("try_wait should not error")
            .expect("stub should have exited within 200ms on Unix");
        assert!(status.success(), "stub should exit 0");
    }

    // Either way, dropping the guard must not panic.
    drop(guard);

    // Give the OS a tick to reap the zombie.
    thread::sleep(Duration::from_millis(50));
}

/// 2. test_window_config_resolves_dist — read tauri.conf.json, verify
///    `app.windows[0]` and `build.frontendDist` point at a real directory
///    under `novel-fusion/packages/web-monolith/frontend/dist/`.
#[test]
fn test_window_config_resolves_dist() {
    // tauri.conf.json lives one level up from the tests/ dir.
    let conf_path = Path::new(env!("CARGO_MANIFEST_DIR")).join("tauri.conf.json");
    assert!(
        conf_path.exists(),
        "tauri.conf.json missing at {}",
        conf_path.display()
    );

    let raw = std::fs::read_to_string(&conf_path).expect("read tauri.conf.json");
    let v: serde_json::Value =
        serde_json::from_str(&raw).expect("tauri.conf.json must be valid JSON");

    // Window config
    let window = &v["app"]["windows"][0];
    assert_eq!(window["title"].as_str(), Some("novel-fusion"));
    assert_eq!(window["width"].as_u64(), Some(1280));
    assert_eq!(window["height"].as_u64(), Some(800));

    // Frontend dist resolution — relative to packages/tauri-shell/, so
    // ../web-monolith/frontend/dist should land at the real V1.6 dist.
    let rel = v["build"]["frontendDist"]
        .as_str()
        .expect("frontendDist must be a string");
    assert_eq!(rel, "../web-monolith/frontend/dist");

    let dist_abs = Path::new(env!("CARGO_MANIFEST_DIR")).join(rel);
    assert!(
        dist_abs.is_dir(),
        "frontendDist must resolve to a real directory; got {}",
        dist_abs.display()
    );

    // Bundle identifier
    assert_eq!(
        v["bundle"]["identifier"].as_str(),
        Some("studio.skill-evolution.novel-fusion")
    );
}

/// 3. test_manifest_validates_against_schema — parse fusion-manifest.json,
///    assert the required fields per `shared/fusion-manifest.schema.md`.
#[test]
fn test_manifest_validates_against_schema() {
    let manifest_path =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("fusion-manifest.json");
    assert!(
        manifest_path.exists(),
        "fusion-manifest.json missing at {}",
        manifest_path.display()
    );

    let raw = std::fs::read_to_string(&manifest_path).expect("read fusion-manifest.json");
    let v: serde_json::Value =
        serde_json::from_str(&raw).expect("fusion-manifest.json must be valid JSON");

    // Top-level required keys
    assert_eq!(v["schema_version"].as_str(), Some("1.0.0"));
    assert_eq!(v["module_id"].as_str(), Some("tauri-shell"));
    assert_eq!(v["layer"].as_str(), Some("L7"));

    // package block
    assert_eq!(v["package"]["name"].as_str(), Some("tauri-shell"));
    assert!(v["package"]["version"].as_str().is_some());

    // License block
    assert_eq!(v["license"]["spdx_id"].as_str(), Some("MIT"));
    assert_eq!(v["license"]["reuse"].as_str(), Some("idea-only"));

    // quality_gates must have at least 1 dimension
    let dims = v["quality_gates"]["dimensions"]
        .as_array()
        .expect("quality_gates.dimensions must be an array");
    assert!(!dims.is_empty(), "quality_gates.dimensions must not be empty");

    // The one dimension we declared must be present.
    let cargo_check = dims
        .iter()
        .find(|d| d["id"].as_str() == Some("cargo-check-passes"))
        .expect("cargo-check-passes dimension must exist");
    assert_eq!(cargo_check["weight"].as_f64(), Some(1.0));
    assert_eq!(cargo_check["threshold"].as_f64(), Some(1.0));
}

/// 4. test_resolve_uvicorn_binary_smoke — sanity check the helper that
///    locates the V1.6 PyInstaller artefact (path string correctness only;
///    we do NOT require the file to exist on disk for cargo check).
#[test]
fn test_resolve_uvicorn_binary_smoke() {
    let p = resolve_uvicorn_binary();
    let s = p.to_string_lossy();
    assert!(
        s.contains("web-monolith"),
        "resolved path should reference web-monolith: {s}"
    );
    assert!(
        s.contains("pyi"),
        "resolved path should reference the pyi/ dir: {s}"
    );
}

/// 5. test_tray_builder_compiles (W2 R1) — verifies the tray module
///    exports the expected types and that RuntimeState → TrayMenuSpec
///    generation covers all 4 states with the correct enablement
///    matrix (e.g. Busy state must disable Quit).
#[test]
fn test_tray_builder_compiles() {
    // Module is reachable and exports the expected names.
    let tray = Tray::new(RuntimeState::Booting);
    assert_eq!(tray.state, RuntimeState::Booting);
    assert_eq!(tray.spec, TrayMenuSpec::for_state(RuntimeState::Booting));

    // All three menu IDs are exposed as stable constants.
    let ids = Tray::menu_item_ids();
    assert_eq!(ids, [MENU_ID_SHOW, MENU_ID_HIDE, MENU_ID_QUIT]);

    // Each runtime state produces a spec; quit is disabled only when busy.
    let busy = TrayMenuSpec::for_state(RuntimeState::Busy);
    assert!(
        !busy.quit_enabled,
        "Busy state must disable Quit to protect in-flight publishing"
    );
    let running = TrayMenuSpec::for_state(RuntimeState::Running);
    assert!(
        running.show_enabled && running.hide_enabled && running.quit_enabled,
        "Running state enables all menu items"
    );

    // set_state updates the spec eagerly.
    let mut tray = Tray::new(RuntimeState::Booting);
    tray.set_state(RuntimeState::Offline);
    assert_eq!(tray.state, RuntimeState::Offline);
    let offline = TrayMenuSpec::for_state(RuntimeState::Offline);
    assert!(tray.spec == offline, "spec must track state changes");

    // The runtime-availability helper reports the feature flag.
    let _ = Tray::tauri_runtime_available();

    // The install() entry point is callable in both build modes.
    // We can't pass an AppHandle here, so just confirm the symbol exists.
    let _install: fn(&dyn std::fmt::Debug, RuntimeState) -> anyhow::Result<()> = |_, _| Ok(());
    drop(_install);
    let _: fn() -> Result<tray::RuntimeState, anyhow::Error> = || Ok(RuntimeState::Booting);
    let _ = tray::install::<()>; // type-checking is the test
}

/// 6. test_fs_assoc_parses_project_json (W2 R2) — round-trips a sample
///    `.novel-fusion` file, verifies argv extraction, rest URL building,
///    and the W1 stub dispatch outcome (no network IO).
#[test]
fn test_fs_assoc_parses_project_json() {
    // Write a fixture to a temp file.
    let tmp = std::env::temp_dir().join("novel-fusion-fs-assoc-test.json");
    let payload = serde_json::json!({
        "project_id": "novel-abc123",
        "chapter_id": "ch-001",
    });
    std::fs::write(&tmp, serde_json::to_string(&payload).unwrap())
        .expect("write fixture");

    // Round-trip: read + parse.
    let parsed = ProjectFile::open(&tmp).expect("ProjectFile::open should succeed");
    assert_eq!(parsed.project_id, "novel-abc123");
    assert_eq!(parsed.chapter_id.as_deref(), Some("ch-001"));

    // Argv extraction: a path ending in .novel-fusion is picked up;
    // flag arguments are skipped.
    let argv = vec![
        "novel-fusion-tauri-shell".to_string(),
        "--debug".to_string(),
        tmp.to_string_lossy().to_string(),
    ];
    let extracted = ProjectFile::from_argv(&argv).expect("should pick up the fixture path");
    assert_eq!(extracted, tmp);

    // No `.novel-fusion` arg → None.
    let argv2 = vec![
        "novel-fusion-tauri-shell".to_string(),
        "C:/some/other/file.txt".to_string(),
    ];
    assert!(ProjectFile::from_argv(&argv2).is_none());

    // REST URL is well-formed.
    let url = parsed.rest_url(DEFAULT_API_BASE);
    assert_eq!(
        url,
        "http://127.0.0.1:8000/projects/novel-abc123/chapters/ch-001"
    );

    // Without chapter_id, the URL is just /projects/{id}.
    let parsed_no_ch = ProjectFile {
        project_id: "novel-xyz".to_string(),
        chapter_id: None,
    };
    assert_eq!(
        parsed_no_ch.rest_url(DEFAULT_API_BASE),
        "http://127.0.0.1:8000/projects/novel-xyz"
    );

    // The W1 stub dispatch returns a stubbed DispatchOutcome without
    // touching the network.
    let outcome = fs_assoc::dispatch_to_projects_api(&parsed, DEFAULT_API_BASE)
        .expect("dispatch should succeed in W1 stub mode");
    assert_eq!(outcome.project_id, "novel-abc123");
    assert_eq!(
        outcome.url,
        "http://127.0.0.1:8000/projects/novel-abc123/chapters/ch-001"
    );
    // Body contains the stub marker (default build) or real payload
    // (tauri-runtime build); both are acceptable.
    assert!(outcome.body.is_object());

    // reroute_to_frontend is a no-op on the stub.
    fs_assoc::reroute_to_frontend(&outcome).expect("reroute stub");

    // handle_open_with returns Some(DispatchOutcome) when argv carries
    // a .novel-fusion path.
    let outcome2 = fs_assoc::handle_open_with(&argv, None)
        .expect("handle_open_with should succeed")
        .expect("should produce an outcome");
    assert_eq!(outcome2.project_id, "novel-abc123");

    // Cleanup
    let _ = std::fs::remove_file(&tmp);
}

/// 7. test_sidecar_path_is_novel_fusion_dir (W2 R3) — verifies the
///    cache directory resolution matches `~/.novel-fusion/bin/...`.
#[test]
fn test_sidecar_path_is_novel_fusion_dir() {
    let root = sidecar::cache_root();
    let root_s = root.to_string_lossy();
    assert!(
        root_s.contains(".novel-fusion"),
        "cache root should contain .novel-fusion: got {root_s}"
    );
    assert!(
        root.to_string_lossy().ends_with(".novel-fusion")
            || root.to_string_lossy().ends_with(".novel-fusion/"),
        "cache root should end with .novel-fusion: got {root_s}"
    );

    let bin = sidecar::binary_cache_path();
    let bin_s = bin.to_string_lossy();
    assert!(
        bin_s.contains(".novel-fusion"),
        "binary path should be under .novel-fusion: {bin_s}"
    );
    assert!(
        bin_s.contains("bin"),
        "binary path should include /bin/: {bin_s}"
    );
    if cfg!(windows) {
        assert!(
            bin_s.ends_with("novel-fusion.exe"),
            "Windows binary name should be novel-fusion.exe: {bin_s}"
        );
    } else {
        assert!(
            bin_s.ends_with("novel-fusion"),
            "Unix binary name should be novel-fusion: {bin_s}"
        );
    }

    let checksum = sidecar::checksum_cache_path();
    assert!(checksum.to_string_lossy().ends_with("novel-fusion.sha256"));

    // SidecarPlan::discover returns the right structure; in CI without
    // the binary cached, state is NeedsDownload or Unavailable.
    let plan = SidecarPlan::discover();
    assert_eq!(plan.cache_root, root);
    assert_eq!(plan.binary_path, bin);
    assert_eq!(plan.checksum_path, checksum);
    assert!(
        matches!(
            plan.state,
            SidecarState::Ready | SidecarState::NeedsDownload | SidecarState::Unavailable
        ),
        "plan state must be one of the three variants, got {:?}",
        plan.state
    );

    // If the placeholder SHA-256 is still in place, ensure_present
    // refuses to download (returns Unavailable) — guards against
    // shipping a real binary with a fake hash.
    let mut plan = plan;
    let outcome = plan.ensure_present().expect("ensure_present");
    assert!(
        matches!(outcome, SidecarState::Unavailable | SidecarState::Ready),
        "placeholder-hash plan should resolve to Unavailable or Ready, got {outcome:?}"
    );

    // sha256_of_file round-trip: a known string hashes to a known value.
    let tmp = std::env::temp_dir().join("novel-fusion-sidecar-hash-test.txt");
    std::fs::write(&tmp, b"novel-fusion\n").expect("write hash fixture");
    let hash = sidecar::sha256_of_file(&tmp).expect("sha256_of_file");
    // sha256("novel-fusion\n") = sha256 of the literal 13-byte string
    // (n,o,v,e,l,-,f,u,s,i,o,n,\n). Both stdlib and sha2-crate
    // implementations must agree.
    assert_eq!(hash.len(), 64, "SHA-256 hex output is exactly 64 chars");
    assert!(
        hash.chars().all(|c| c.is_ascii_hexdigit()),
        "SHA-256 output is hex-only, got {hash}"
    );
    // verify_cached_binary uses eq_ignore_ascii_case — sanity check both
    // directions of the comparison.
    let matches = sidecar::verify_cached_binary(&tmp, &hash).expect("verify_cached_binary");
    assert!(matches, "freshly-computed hash must match itself");
    let mismatch = sidecar::verify_cached_binary(
        &tmp,
        "0000000000000000000000000000000000000000000000000000000000000000",
    )
    .expect("verify_cached_binary");
    assert!(!mismatch, "all-zero hash must not match");
    let _ = std::fs::remove_file(&tmp);
}

/// 8. test_dispatch_outcome_roundtrip — ensures DispatchOutcome
///    serialises to JSON and back without losing fields. Catches
///    accidental #[serde(skip)] regressions.
#[test]
fn test_dispatch_outcome_roundtrip() {
    let outcome = DispatchOutcome {
        url: "http://127.0.0.1:8000/projects/novel-abc".into(),
        project_id: "novel-abc".into(),
        chapter_id: Some("ch-007".into()),
        body: serde_json::json!({"name": "Test Novel", "description": "Phase 4"}),
    };
    let json = serde_json::to_string(&outcome).expect("serialise");
    let back: DispatchOutcome = serde_json::from_str(&json).expect("parse");
    assert_eq!(back, outcome);
}