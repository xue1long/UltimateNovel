//! System tray (R1) — Tauri 2 tray icon + menu for novel-fusion.
//!
//! V1.7 Phase 5 S1.W2 acceptance gate #13: `tauri_tray_works`.
//!
//! Provides three menu items:
//!
//! - **Show/Hide window** — toggles the main Tauri window visibility
//! - **Quit** — sends a window close event that the runtime treats as
//!   graceful exit (and `ChildGuard` in `lib.rs` then kills the uvicorn
//!   child process)
//!
//! The menu is built from a `RuntimeState` enum so future gates (e.g.
//! "Pause publishing pipeline" from ADR-0023 §2) can be added without
//! rewriting the wiring.

use serde::{Deserialize, Serialize};

/// Snapshot of the app runtime state that the tray reflects.
///
/// Tauri 2's tray menu builder requires `Send + Sync + 'static`, so we
/// store the state behind an `Arc<Mutex<…>>` registered on the App
/// handle. This struct is what the menu reads; mutations happen via
/// `TrayHandle::set_state`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RuntimeState {
    /// Uvicorn child not yet spawned (cold start).
    Booting,
    /// Uvicorn is up and the SPA is serving.
    Running,
    /// A long-running task (publishing, TTS) is in flight.
    Busy,
    /// Tray menu should grey out actions that touch the backend.
    Offline,
}

impl Default for RuntimeState {
    fn default() -> Self {
        RuntimeState::Booting
    }
}

/// Item IDs returned by `Tray::menu_items`. The Tauri runtime uses these
/// as stable identifiers when emitting `MenuEvent`s.
pub const MENU_ID_SHOW: &str = "tray.show";
pub const MENU_ID_HIDE: &str = "tray.hide";
pub const MENU_ID_QUIT: &str = "tray.quit";

/// Description of the menu items a `Tray` would register, exposed for
/// tests and for non-Tauri consumers (CLI / smoke tests).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TrayMenuSpec {
    pub show_label: String,
    pub hide_label: String,
    pub quit_label: String,
    pub show_enabled: bool,
    pub hide_enabled: bool,
    pub quit_enabled: bool,
}

impl TrayMenuSpec {
    /// Compute the spec for a given runtime state.
    pub fn for_state(state: RuntimeState) -> Self {
        match state {
            RuntimeState::Booting => Self {
                show_label: "Show novel-fusion".into(),
                hide_label: "Hide".into(),
                quit_label: "Quit".into(),
                show_enabled: true,
                hide_enabled: false,
                quit_enabled: true,
            },
            RuntimeState::Running => Self {
                show_label: "Show novel-fusion".into(),
                hide_label: "Hide".into(),
                quit_label: "Quit".into(),
                show_enabled: true,
                hide_enabled: true,
                quit_enabled: true,
            },
            RuntimeState::Busy => Self {
                show_label: "Show novel-fusion (publishing…)".into(),
                hide_label: "Hide".into(),
                quit_label: "Quit after publishing".into(),
                show_enabled: true,
                hide_enabled: true,
                // Block quit while a publish job is in flight to avoid
                // orphaning the uvicorn child's WS pipeline.
                quit_enabled: false,
            },
            RuntimeState::Offline => Self {
                show_label: "Show novel-fusion (offline)".into(),
                hide_label: "Hide".into(),
                quit_label: "Quit".into(),
                show_enabled: true,
                hide_enabled: true,
                quit_enabled: true,
            },
        }
    }
}

/// The `Tray` type that `main.rs` constructs at startup.
///
/// In the W2 build (when the `tauri-runtime` feature is enabled), the
/// constructor wires `TrayIconBuilder` + a `Menu` and registers event
/// handlers on the `AppHandle`. In the W1 stub build (default), the
/// struct holds the spec only — no Tauri runtime calls are made — so
/// `cargo check` / `cargo test` still work without a display.
#[derive(Debug, Clone)]
pub struct Tray {
    pub state: RuntimeState,
    pub spec: TrayMenuSpec,
}

impl Tray {
    /// Create a new Tray pinned to the given initial state.
    pub fn new(state: RuntimeState) -> Self {
        let spec = TrayMenuSpec::for_state(state);
        Self { state, spec }
    }

    /// Update the runtime state; the spec is recomputed eagerly so the
    /// next Tauri menu rebuild uses fresh labels/enabled flags.
    pub fn set_state(&mut self, state: RuntimeState) {
        self.state = state;
        self.spec = TrayMenuSpec::for_state(state);
    }

    /// Return the three menu item IDs in stable order.
    pub fn menu_item_ids() -> [&'static str; 3] {
        [MENU_ID_SHOW, MENU_ID_HIDE, MENU_ID_QUIT]
    }

    /// True if the Tauri runtime is enabled for this build. The Tray
    /// struct is always constructible, but only the W2 binary path
    /// actually registers the icon with the OS.
    pub fn tauri_runtime_available() -> bool {
        cfg!(feature = "tauri-runtime")
    }
}

// ---------------------------------------------------------------------------
// Tauri 2 integration — only compiled when the runtime feature is enabled.
// Keeps `cargo check` cheap and display-free in the default build.
// ---------------------------------------------------------------------------
#[cfg(feature = "tauri-runtime")]
mod tauri_integration {
    use super::{RuntimeState, Tray, MENU_ID_HIDE, MENU_ID_QUIT, MENU_ID_SHOW};
    use anyhow::{Context, Result};
    use tauri::{
        menu::{Menu, MenuEvent, MenuItem, PredefinedMenuItem},
        tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
        AppHandle, Manager, Runtime,
    };

    impl Tray {
        /// Register the tray icon + menu on the given Tauri `AppHandle`.
        ///
        /// This call attaches three menu items + the standard quit
        /// predef, and listens for clicks to toggle the main window.
        pub fn register_on_app<R: Runtime>(&self, app: &AppHandle<R>) -> Result<()> {
            let show_item = MenuItem::with_id(app, MENU_ID_SHOW, &self.spec.show_label, true, self.spec.show_enabled)
                .context("failed to build Show menu item")?;
            let hide_item = MenuItem::with_id(app, MENU_ID_HIDE, &self.spec.hide_label, true, self.spec.hide_enabled)
                .context("failed to build Hide menu item")?;
            let quit_item = MenuItem::with_id(app, MENU_ID_QUIT, &self.spec.quit_label, true, self.spec.quit_enabled)
                .context("failed to build Quit menu item")?;
            let sep = PredefinedMenuItem::separator(app).context("failed to build separator")?;

            let menu = Menu::with_items(app, &[&show_item, &hide_item, &sep, &quit_item])
                .context("failed to assemble tray menu")?;

            TrayIconBuilder::with_id("novel-fusion-tray")
                .icon(app.default_window_icon().cloned().unwrap_or_else(|| {
                    // Fallback: load from the bundle config if the
                    // default isn't registered yet.
                    app.tauri_config()
                        .and_then(|c| c.bundle.icon.clone())
                        .and_then(|icons| icons.into_iter().next())
                        .and_then(|path| tauri::image::Image::from_path(&path).ok())
                        .unwrap_or_else(|| tauri::image::Image::new_owned(vec![0u8; 4], 1, 1))
                }))
                .menu(&menu)
                .show_menu_on_left_click(false)
                .tooltip("novel-fusion")
                .on_menu_event(move |app, event: MenuEvent| handle_menu_event(app, event))
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        toggle_main_window(tray.app_handle());
                    }
                })
                .build(app)
                .context("failed to build tray icon")?;

            Ok(())
        }
    }

    fn handle_menu_event<R: Runtime>(app: &AppHandle<R>, event: MenuEvent) {
        match event.id().as_ref() {
            MENU_ID_SHOW => {
                if let Some(win) = app.get_webview_window("main") {
                    let _ = win.show();
                    let _ = win.set_focus();
                }
            }
            MENU_ID_HIDE => {
                if let Some(win) = app.get_webview_window("main") {
                    let _ = win.hide();
                }
            }
            MENU_ID_QUIT => {
                // Closing the main window triggers the Drop on
                // ChildGuard which kills the uvicorn child.
                if let Some(win) = app.get_webview_window("main") {
                    let _ = win.close();
                }
                app.exit(0);
            }
            _ => {}
        }
    }

    fn toggle_main_window<R: Runtime>(app: &AppHandle<R>) {
        if let Some(win) = app.get_webview_window("main") {
            match win.is_visible() {
                Ok(true) => {
                    let _ = win.hide();
                }
                _ => {
                    let _ = win.show();
                    let _ = win.set_focus();
                }
            }
        }
    }

    /// Convenience entry point used by `main.rs` after `tauri::Builder`
    /// boots. Updates the tray's stored state to `Running` and registers
    /// the icon on the app handle.
    pub fn install<R: Runtime>(app: &AppHandle<R>, state: RuntimeState) -> Result<()> {
        let tray = Tray::new(state);
        tray.register_on_app(app)?;
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Stubs for the default (display-free) build so the symbols exist.
// ---------------------------------------------------------------------------
#[cfg(not(feature = "tauri-runtime"))]
mod tauri_integration {
    use super::{RuntimeState, Tray};
    use anyhow::Result;
    use std::marker::PhantomData;

    impl Tray {
        /// No-op in the W1 stub build. Returns Ok so call sites don't
        /// diverge.
        pub fn register_on_app<R>(&self, _app: &R) -> Result<()> {
            let _ = PhantomData::<R>;
            Ok(())
        }
    }

    pub fn install<R>(_app: &R, _state: RuntimeState) -> Result<()> {
        Ok(())
    }
}

pub use tauri_integration::install;