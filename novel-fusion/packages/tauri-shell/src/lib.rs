//! tauri-shell library entry — exposes `run()` for use from `main.rs` and integration tests.
//!
//! novel-fusion V1.7 Phase 5 S1.W2: full Tauri 2 desktop shell with:
//!
//! - Spawn/kill lifecycle for the V1.6 PyInstaller binary
//! - System tray (W2 R1) — see [`tray`]
//! - File association for `.novel-fusion` (W2 R2) — see [`fs_assoc`]
//! - Sidecar download for the V1.6 binary (W2 R3) — see [`sidecar`]
//!
//! V2.3 mobile companion (subagent N):
//!
//! - iOS / Android platform detection + Capacitor plugin bridge — [`mobile`]
//! - Push notification token registration (APNs + FCM) — [`mobile::push_notifications`]
//! - Biometric authentication (Face ID / Touch ID / Fingerprint) — [`mobile::biometric`]
//!
//! The actual Tauri window/frontend hosting lives in `main.rs`; this
//! module focuses on the lifecycle plumbing so it can be tested without
//! a display.

pub mod tray;
pub mod fs_assoc;
pub mod sidecar;

#[cfg(any(feature = "tauri-mobile", feature = "mobile-ios", feature = "mobile-android"))]
pub mod mobile;

use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

use anyhow::{Context, Result};

/// Guard struct: holds the spawned child process and terminates it on drop.
/// Used by `run()` to ensure the V1.6 uvicorn-backed binary is killed when
/// the Tauri window closes or the test harness tears down.
pub struct ChildGuard {
    child: Option<Child>,
}

impl ChildGuard {
    /// Wait for the child to exit and return its exit status.
    pub fn wait(&mut self) -> Result<std::process::ExitStatus> {
        match self.child.as_mut() {
            Some(c) => Ok(c.wait().context("failed to wait on child process")?),
            None => anyhow::bail!("ChildGuard has no active child (already consumed)"),
        }
    }

    /// Try to wait without blocking (non-blocking poll).
    pub fn try_wait(&mut self) -> Result<Option<std::process::ExitStatus>> {
        match self.child.as_mut() {
            Some(c) => Ok(c.try_wait().context("try_wait failed")?),
            None => Ok(None),
        }
    }

    /// PID accessor (mostly for diagnostics / tests).
    pub fn pid(&self) -> Option<u32> {
        self.child.as_ref().map(|c| c.id())
    }
}

impl Drop for ChildGuard {
    fn drop(&mut self) {
        if let Some(mut child) = self.child.take() {
            // Best-effort termination — ignore errors since we may already be unwinding.
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

/// Spawn the given binary as a child process. The returned `ChildGuard`
/// will kill the process on drop (mirrors Tauri's expected app-lifecycle
/// behaviour: when the window closes, uvicorn must die too).
///
/// `uvicorn_path` is the path to the V1.6 PyInstaller binary
/// (`novel-fusion.exe` on Windows, `novel-fusion` on Unix). For tests we
/// pass a stub binary that exits quickly.
pub fn run(uvicorn_path: &Path) -> Result<ChildGuard> {
    if !uvicorn_path.exists() {
        anyhow::bail!("uvicorn binary not found at {}", uvicorn_path.display());
    }

    let mut cmd = Command::new(uvicorn_path);
    cmd.stdout(Stdio::null())
        .arg("--kill-on-exit")
        .stderr(Stdio::null());

    // Spawn the child. On failure, surface a contextual error.
    let child = cmd
        .spawn()
        .with_context(|| format!("failed to spawn {}", uvicorn_path.display()))?;

    Ok(ChildGuard { child: Some(child) })
}

/// Resolve the V1.6 PyInstaller binary path relative to the current crate.
/// Used by `main.rs` and by integration tests.
pub fn resolve_uvicorn_binary() -> PathBuf {
    // The PyInstaller artefact lives at:
    //   <monorepo>/packages/web-monolith/dist/pyi/novel-fusion[.exe]
    let exe_name = if cfg!(windows) {
        "novel-fusion.exe"
    } else {
        "novel-fusion"
    };
    let mut p = PathBuf::from("..");
    p.push("web-monolith");
    p.push("dist");
    p.push("pyi");
    p.push(exe_name);
    p
}

/// The stub binary used by integration tests: `/usr/bin/true` on Unix,
/// `cmd.exe /c exit 0` on Windows. We don't actually invoke it here —
/// tests pass `Path::new("/usr/bin/true")` etc. directly — but this
/// helper is provided as a convenience for downstream code.
pub fn default_stub_binary() -> &'static str {
    if cfg!(windows) {
        "cmd.exe"
    } else {
        "/usr/bin/true"
    }
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    #[test]
    fn resolve_uvicorn_binary_has_expected_suffix() {
        let p = resolve_uvicorn_binary();
        let s = p.to_string_lossy();
        if cfg!(windows) {
            assert!(s.ends_with("novel-fusion.exe"), "got {s}");
        } else {
            assert!(s.ends_with("novel-fusion"), "got {s}");
        }
    }

    #[test]
    fn default_stub_binary_is_non_empty() {
        assert!(!default_stub_binary().is_empty());
    }
}