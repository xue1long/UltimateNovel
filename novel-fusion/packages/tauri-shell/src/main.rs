//! Tauri 2 desktop shell — `novel-fusion-tauri-shell` binary entry point.
//!
//! V1.7 Phase 5 S1.W2: full Tauri 2 runtime + WebView2 + sidecar + tray
//! + `.novel-fusion` file association.
//!
//! Boot sequence:
//!
//! 1. Resolve the V1.6 PyInstaller binary via the sidecar cache
//!    (download + SHA-256 verify if not cached yet).
//! 2. Spawn it as a child process so uvicorn boots inside the same
//!    lifecycle (`ChildGuard` kills it on Drop).
//! 3. If `argv[1]` is a `.novel-fusion` file, parse it and dispatch to
//!    `/projects/{project_id}` once the SPA is up.
//! 4. Boot the Tauri 2 runtime with the tray icon + menu.
//!
//! The runtime itself is gated behind the `tauri-runtime` cargo
//! feature so `cargo check` (no display) still succeeds.

use std::path::PathBuf;

use tauri_shell::{
    fs_assoc::{self, ProjectFile},
    resolve_uvicorn_binary,
    run as spawn_uvicorn,
    sidecar::{SidecarPlan, SidecarState},
    tray::{self, RuntimeState},
};

fn main() -> anyhow::Result<()> {
    // 1. Sidecar: locate (and, when the runtime feature is on, fetch)
    //    the V1.6 PyInstaller binary. If the sidecar cache is ready, we
    //    prefer it over the relative `./../web-monolith/dist/pyi` path.
    let mut plan = SidecarPlan::discover();
    plan.ensure_present()?;
    let uvicorn_path: PathBuf = if plan.state == SidecarState::Ready {
        plan.binary_path.clone()
    } else {
        resolve_uvicorn_binary()
    };

    if uvicorn_path.exists() {
        let _guard = spawn_uvicorn(&uvicorn_path)?;
        // _guard is dropped at scope exit → child killed → no zombies.
    } else {
        eprintln!(
            "[tauri-shell] uvicorn binary not found at {} — running Tauri window standalone (W2 stub).",
            uvicorn_path.display()
        );
    }

    // 2. File association: if the OS launched us with a .novel-fusion
    //    file, dispatch it to /projects now so the deep-link is in
    //    place before the SPA mounts.
    let argv: Vec<String> = std::env::args().collect();
    match ProjectFile::from_argv(&argv) {
        Some(path) => match fs_assoc::handle_open_with(&argv, None) {
            Ok(Some(outcome)) => {
                println!(
                    "[tauri-shell] dispatched deep-link to {}",
                    outcome.url
                );
                let _ = fs_assoc::reroute_to_frontend(&outcome);
            }
            Ok(None) => {
                eprintln!(
                    "[tauri-shell] no project payload for path {}",
                    path.display()
                );
            }
            Err(err) => {
                eprintln!(
                    "[tauri-shell] failed to dispatch {}: {err:?}",
                    path.display()
                );
            }
        },
        None => {
            // Cold start — no file association. Normal app launch.
        }
    }

    // 3. Boot the Tauri 2 runtime with our tauri.conf.json config.
    #[cfg(feature = "tauri-runtime")]
    {
        tauri::Builder::default()
            .setup(|app| {
                // Register the tray icon + menu after the runtime is up
                // so the default window icon is available.
                let handle = app.handle().clone();
                let _ = tray::install(&handle, RuntimeState::Running);
                Ok(())
            })
            .run(tauri::generate_context!())
            .expect("error while running tauri application");
        return Ok(());
    }

    #[cfg(not(feature = "tauri-runtime"))]
    {
        // W1 stub: just print what we *would* do, then exit cleanly so
        // `cargo run` and `cargo test` both terminate.
        println!("[tauri-shell] W2 stub — Tauri runtime disabled in this build.");
        println!("[tauri-shell] Would host: ../web-monolith/frontend/dist");
        println!("[tauri-shell] Window: 1280x800, title='novel-fusion'");
        println!("[tauri-shell] Tray: Show / Hide / Quit");
        println!("[tauri-shell] Sidecar cache: {}", plan.binary_path.display());
        println!("[tauri-shell] Sidecar state: {:?}", plan.state);
        Ok(())
    }
}