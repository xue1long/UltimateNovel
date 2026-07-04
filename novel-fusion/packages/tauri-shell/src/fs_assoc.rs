//! File association (R2) — `.novel-fusion` double-click handler.
//!
//! V1.7 Phase 5 S1.W2 acceptance gate #14: `tauri_fs_association`.
//!
//! Wire flow:
//!
//! 1. The OS (Windows / macOS / Linux desktop) launches the Tauri app
//!    with the file path as `argv[1]`.
//! 2. `main.rs` calls [`ProjectFile::from_argv`] to extract the path.
//! 3. [`ProjectFile::open`] reads + parses the file as JSON and routes
//!    to the V1.6 web-monolith `/projects/{project_id}` REST endpoint
//!    via [`dispatch_to_projects_api`].
//! 4. If the project is found, the frontend receives a deep-link event
//!    and jumps straight to that project's chapter view.
//!
//! File format (see ADR-0023 §2):
//!
//! ```json
//! { "project_id": "novel-abc123", "chapter_id": "ch-001" }
//! ```
//!
//! `chapter_id` is optional — only `project_id` is required.

use std::path::{Path, PathBuf};

use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};

/// Default HTTP port for the spawned V1.6 uvicorn binary. Matches
/// `web-monolith/src/web_monolith/main.py` default.
pub const DEFAULT_API_BASE: &str = "http://127.0.0.1:8000";

/// Parsed `.novel-fusion` payload. The on-disk JSON has the same shape
/// as the V1.6 `ProjectRead` schema; only the required subset is
/// enforced here.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProjectFile {
    /// Stable project ID (UUID-ish, issued by `POST /projects`).
    pub project_id: String,
    /// Optional chapter hint. If absent, the frontend opens the
    /// project's TOC.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub chapter_id: Option<String>,
}

impl ProjectFile {
    /// Read + parse a `.novel-fusion` file from disk.
    pub fn open(path: &Path) -> Result<Self> {
        if !path.exists() {
            bail!("project file does not exist: {}", path.display());
        }
        let raw = std::fs::read_to_string(path)
            .with_context(|| format!("failed to read {}", path.display()))?;
        let parsed: ProjectFile = serde_json::from_str(&raw)
            .with_context(|| format!("invalid .novel-fusion JSON at {}", path.display()))?;
        if parsed.project_id.trim().is_empty() {
            bail!("project_id is empty in {}", path.display());
        }
        Ok(parsed)
    }

    /// Extract the file path from `argv`. The Tauri 2 main entry is
    /// invoked as `novel-fusion-tauri-shell <path-to-file.novel-fusion>`
    /// when the OS dispatches a double-click event.
    pub fn from_argv(argv: &[String]) -> Option<PathBuf> {
        // argv[0] is the binary itself; the file path is the first
        // non-flag argument that ends in `.novel-fusion`.
        argv.iter().skip(1).find_map(|arg| {
            if arg.starts_with('-') {
                return None;
            }
            let p = PathBuf::from(arg);
            if p.extension().and_then(|s| s.to_str()) == Some("novel-fusion") {
                Some(p)
            } else {
                None
            }
        })
    }

    /// Render the REST URL the frontend (or this shell) should call.
    pub fn rest_url(&self, api_base: &str) -> String {
        let base = api_base.trim_end_matches('/');
        if let Some(chapter) = &self.chapter_id {
            format!(
                "{}/projects/{}/chapters/{}",
                base, self.project_id, chapter
            )
        } else {
            format!("{}/projects/{}", base, self.project_id)
        }
    }
}

/// Dispatch a parsed project file to the V1.6 web-monolith `/projects`
/// REST endpoint and return the response body.
///
/// `api_base` defaults to [`DEFAULT_API_BASE`] but is parameterised so
/// tests can stub it. In the W1 stub build (no `ureq` available) this
/// short-circuits to a JSON echo; the real network call lives in
/// `dispatch_to_projects_api_http` and is exercised when the
/// `tauri-runtime` feature is enabled (it brings the HTTP stack in).
pub fn dispatch_to_projects_api(
    parsed: &ProjectFile,
    api_base: &str,
) -> Result<DispatchOutcome> {
    let url = parsed.rest_url(api_base);
    #[cfg(feature = "tauri-runtime")]
    {
        dispatch_to_projects_api_http(parsed, api_base, &url)
    }
    #[cfg(not(feature = "tauri-runtime"))]
    {
        // W1 stub: build the request object but skip the network round
        // trip so `cargo test` is offline-safe.
        Ok(DispatchOutcome {
            url,
            project_id: parsed.project_id.clone(),
            chapter_id: parsed.chapter_id.clone(),
            body: serde_json::json!({
                "stub": true,
                "note": "tauri-runtime feature disabled — set --features tauri-runtime to dispatch",
            }),
        })
    }
}

#[cfg(feature = "tauri-runtime")]
fn dispatch_to_projects_api_http(
    parsed: &ProjectFile,
    _api_base: &str,
    url: &str,
) -> Result<DispatchOutcome> {
    use std::time::Duration;
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(5))
        .build();
    let resp = agent
        .get(url)
        .call()
        .with_context(|| format!("GET {url} failed"))?;
    let status = resp.status();
    let body: serde_json::Value = resp
        .into_json()
        .with_context(|| format!("failed to parse {url} response body"))?;
    if status >= 400 {
        bail!("project dispatch returned HTTP {status} for {url}");
    }
    Ok(DispatchOutcome {
        url: url.to_string(),
        project_id: parsed.project_id.clone(),
        chapter_id: parsed.chapter_id.clone(),
        body,
    })
}

/// Returned by [`dispatch_to_projects_api`]. Captures both the URL we
/// called and the JSON body so the frontend can hydrate without a
/// second round-trip.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct DispatchOutcome {
    pub url: String,
    pub project_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub chapter_id: Option<String>,
    pub body: serde_json::Value,
}

/// Top-level entry used by `main.rs` from the Tauri single-instance
/// callback. Accepts a raw argv slice + optional API base URL.
pub fn handle_open_with(argv: &[String], api_base: Option<&str>) -> Result<Option<DispatchOutcome>> {
    let path = match ProjectFile::from_argv(argv) {
        Some(p) => p,
        None => return Ok(None),
    };
    let parsed = ProjectFile::open(&path)
        .with_context(|| format!("failed to parse {}", path.display()))?;
    let base = api_base.unwrap_or(DEFAULT_API_BASE);
    let outcome = dispatch_to_projects_api(&parsed, base)?;
    Ok(Some(outcome))
}

/// Convenience used by the Tauri single-instance plugin when a second
/// launch is detected (e.g. user double-clicked another `.novel-fusion`
/// file while the app was already running).
pub fn reroute_to_frontend(outcome: &DispatchOutcome) -> Result<()> {
    if outcome.body.get("stub").and_then(|v| v.as_bool()).unwrap_or(false) {
        return Ok(()); // W1 stub — nothing to do.
    }
    // The actual emit happens inside the Tauri runtime via
    // `app.emit("deep-link", outcome)`. Here we only validate the
    // payload shape.
    if outcome.project_id.is_empty() {
        return Err(anyhow!("DispatchOutcome.project_id is empty"));
    }
    Ok(())
}