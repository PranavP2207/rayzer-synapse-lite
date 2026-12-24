//! Rayzer Synapse Lite — Tauri v2 application shell, native system tray, and IPC commands.
//!
//! Zero-RAM-when-closed lifecycle:
//! Closing the Settings window destroys the WebView2 instance completely while the
//! Rust tray icon + Win32 mouse remapper stay resident (~5-8 MB RAM). Clicking the
//! tray icon recreates the Settings window on demand.

mod config;
mod startup;
mod win_hid;
mod win_mapper;

use crate::config::{
    default_config_path, load_config, save_config_atomic, validate_config, AppConfig,
    LightingPresetConfig,
};
use crate::win_hid::{RazerDeviceInfo, RazerLightingController};
use crate::win_mapper::MouseRemapper;
use razer_core::protocol::DeviceMode;
use std::path::PathBuf;
use std::sync::{Arc, RwLock};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::window::{Effect, EffectsBuilder};
use tauri::{
    AppHandle, Emitter, Manager, RunEvent, State, Theme, WebviewUrl, WebviewWindowBuilder,
    WindowEvent,
};

pub struct SharedAppState {
    pub config_path: PathBuf,
    pub config: Arc<RwLock<AppConfig>>,
    pub lighting: Arc<RazerLightingController>,
    pub remapper: MouseRemapper,
}

impl SharedAppState {
    pub fn apply_preset_index(&self, idx: usize, persist: bool) -> bool {
        let (preset, maybe_save) = {
            let Ok(mut cfg) = self.config.write() else {
                return false;
            };
            if cfg.lighting.presets.is_empty() {
                return false;
            }
            let target = idx % cfg.lighting.presets.len();
            let changed = cfg.lighting.active_preset != target;
            cfg.lighting.active_preset = target;
            let p = cfg.lighting.presets[target].clone();
            let save_clone = if persist && changed { Some(cfg.clone()) } else { None };
            (p, save_clone)
        };

        if let Some(cfg_to_save) = maybe_save {
            let _ = save_config_atomic(&self.config_path, &cfg_to_save);
        }
        self.lighting.apply_preset(&preset).unwrap_or(false)
    }

    pub fn cycle_lighting(&self) {
        let next_idx = self
            .config
            .read()
            .map(|c| c.lighting.active_preset.saturating_add(1))
            .unwrap_or(0);
        self.apply_preset_index(next_idx, true);
    }
}

fn build_settings_window(handle: &AppHandle) {
    let builder = WebviewWindowBuilder::new(handle, "main", WebviewUrl::App("index.html".into()))
        .title("Rayzer Synapse Lite")
        .inner_size(1020.0, 700.0)
        .min_inner_size(880.0, 600.0)
        .center()
        .focused(true)
        .resizable(true)
        .transparent(true)
        .theme(Some(Theme::Dark));

    if let Ok(win) = builder.build() {
        let _ = win.set_effects(EffectsBuilder::new().effect(Effect::Mica).build());
        if let Some(st) = handle.try_state::<Arc<SharedAppState>>() {
            st.remapper.set_ui_listening(true);
        }
        let h_close = handle.clone();
        win.on_window_event(move |event| {
            if matches!(event, WindowEvent::Destroyed) {
                if let Some(st) = h_close.try_state::<Arc<SharedAppState>>() {
                    st.remapper.set_ui_listening(false);
                }
            }
        });
    }
}

fn open_or_focus_settings_window(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let _ = win.unminimize();
        let _ = win.show();
        let _ = win.set_focus();
        return;
    }

    // Recreate WebView2 window on a separate thread to avoid synchronous tray-hook deadlocks on Windows
    let handle = app.clone();
    std::thread::spawn(move || {
        build_settings_window(&handle);
    });
}

fn build_tray_menu(app: &AppHandle, state: &SharedAppState) -> tauri::Result<Menu<tauri::Wry>> {
    let presets = state
        .config
        .read()
        .map(|c| c.lighting.presets.clone())
        .unwrap_or_default();
    let remap_label = if state.remapper.is_enabled() {
        "Pause Button Remapping"
    } else {
        "Resume Button Remapping"
    };

    let open_item = MenuItem::with_id(app, "open_settings", "Open Settings...", true, None::<&str>)?;
    let toggle_item = MenuItem::with_id(app, "toggle_remap", remap_label, true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;

    let preset_sub = Submenu::new(app, "Mouse Lighting Pattern", true)?;
    for (i, p) in presets.iter().enumerate() {
        let item = MenuItem::with_id(app, format!("preset_{i}"), &p.name, true, None::<&str>)?;
        preset_sub.append(&item)?;
    }

    let bright_sub = Submenu::new(app, "Mouse Brightness", true)?;
    for pct in [100u8, 75, 50, 25, 0] {
        let label = if pct == 0 { "Off (0%)".to_string() } else { format!("{pct}%") };
        let item = MenuItem::with_id(app, format!("bright_{pct}"), label, true, None::<&str>)?;
        bright_sub.append(&item)?;
    }

    let sep2 = PredefinedMenuItem::separator(app)?;
    let quit_item = MenuItem::with_id(app, "quit", "Quit Rayzer Synapse Lite", true, None::<&str>)?;

    Menu::with_items(
        app,
        &[&open_item, &toggle_item, &sep1, &preset_sub, &bright_sub, &sep2, &quit_item],
    )
}

// --- Tauri IPC Commands ---

#[tauri::command]
fn get_config(state: State<'_, Arc<SharedAppState>>) -> Result<AppConfig, String> {
    state
        .config
        .read()
        .map(|c| c.clone())
        .map_err(|_| "Config lock poisoned".to_string())
}

#[tauri::command]
fn save_config(
    app: AppHandle,
    state: State<'_, Arc<SharedAppState>>,
    new_config: AppConfig,
) -> Result<(), String> {
    validate_config(&new_config)?;
    save_config_atomic(&state.config_path, &new_config)?;
    state.lighting.update_device_config(&new_config.device);
    if let Ok(mut g) = state.config.write() {
        *g = new_config;
    }
    if let Some(tray) = app.tray_by_id("main-tray") {
        if let Ok(menu) = build_tray_menu(&app, &state) {
            let _ = tray.set_menu(Some(menu));
        }
    }
    Ok(())
}

#[tauri::command]
async fn probe_devices(state: State<'_, Arc<SharedAppState>>) -> Result<Vec<RazerDeviceInfo>, String> {
    let lighting = state.lighting.clone();
    tauri::async_runtime::spawn_blocking(move || lighting.probe())
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn apply_lighting_preset(
    state: State<'_, Arc<SharedAppState>>,
    preset: LightingPresetConfig,
) -> Result<bool, String> {
    let lighting = state.lighting.clone();
    tauri::async_runtime::spawn_blocking(move || lighting.apply_preset(&preset))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn set_brightness(
    state: State<'_, Arc<SharedAppState>>,
    level: u8,
    zone: String,
) -> Result<bool, String> {
    let lighting = state.lighting.clone();
    tauri::async_runtime::spawn_blocking(move || lighting.set_brightness(level, &zone))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn set_normal_mode(state: State<'_, Arc<SharedAppState>>) -> Result<bool, String> {
    let lighting = state.lighting.clone();
    tauri::async_runtime::spawn_blocking(move || lighting.set_device_mode(DeviceMode::Normal))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn get_remapping_enabled(state: State<'_, Arc<SharedAppState>>) -> bool {
    state.remapper.is_enabled()
}

#[tauri::command]
fn set_remapping_enabled(
    app: AppHandle,
    state: State<'_, Arc<SharedAppState>>,
    enabled: bool,
) -> bool {
    state.remapper.set_enabled(enabled);
    if let Some(tray) = app.tray_by_id("main-tray") {
        if let Ok(menu) = build_tray_menu(&app, &state) {
            let _ = tray.set_menu(Some(menu));
        }
    }
    state.remapper.is_enabled()
}

#[tauri::command]
async fn get_startup_enabled() -> Result<bool, String> {
    tauri::async_runtime::spawn_blocking(startup::is_startup_enabled)
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn set_startup_enabled(enabled: bool) -> Result<bool, String> {
    tauri::async_runtime::spawn_blocking(move || startup::set_startup_enabled(enabled))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn get_elevation_status() -> Result<startup::ElevationStatus, String> {
    tauri::async_runtime::spawn_blocking(startup::get_elevation_status)
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn set_elevated_startup_enabled(enabled: bool) -> Result<startup::ElevationStatus, String> {
    tauri::async_runtime::spawn_blocking(move || startup::set_elevated_startup_enabled(enabled))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn restart_as_admin(app: AppHandle, state: State<'_, Arc<SharedAppState>>) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(startup::restart_as_admin)
        .await
        .map_err(|e| e.to_string())??;
    state.remapper.stop();
    app.exit(0);
    Ok(())
}

#[tauri::command]
fn get_config_path(state: State<'_, Arc<SharedAppState>>) -> String {
    state.config_path.display().to_string()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let start_minimized = std::env::args().any(|a| a == "--minimized");
    if std::env::args().any(|a| a == "--elevated-restart") {
        // Give the non-elevated instance a moment to release its single-instance lock & hooks
        std::thread::sleep(std::time::Duration::from_millis(650));
    }
    let config_path = default_config_path();
    let initial_cfg = load_config(&config_path);
    let config_arc = Arc::new(RwLock::new(initial_cfg.clone()));
    let lighting_arc = Arc::new(RazerLightingController::new(&initial_cfg.device));

    // Weak self-reference pattern for lighting_next and live UI button pulse
    let shared_slot: Arc<RwLock<Option<Arc<SharedAppState>>>> = Arc::new(RwLock::new(None));
    let app_handle_slot: Arc<RwLock<Option<AppHandle>>> = Arc::new(RwLock::new(None));
    let slot_cb = shared_slot.clone();
    let trigger_app_slot = app_handle_slot.clone();
    let remapper = MouseRemapper::start(
        config_arc.clone(),
        Arc::new(move || {
            if let Ok(g) = slot_cb.read() {
                if let Some(st) = g.as_ref() {
                    st.cycle_lighting();
                }
            }
        }),
        Arc::new(move |trigger| {
            if let Ok(g) = trigger_app_slot.read() {
                if let Some(app) = g.as_ref() {
                    if let Some(win) = app.get_webview_window("main") {
                        let _ = win.emit("mouse-trigger", trigger);
                    }
                }
            }
        }),
    );

    let shared = Arc::new(SharedAppState {
        config_path,
        config: config_arc,
        lighting: lighting_arc,
        remapper,
    });
    if let Ok(mut g) = shared_slot.write() {
        *g = Some(shared.clone());
    }

    // Sequential startup HID init on one background thread (zero USB HID buffer race)
    let startup_shared = shared.clone();
    std::thread::Builder::new()
        .name("hid-startup".into())
        .spawn(move || {
            let (ensure_normal, apply_light, active_idx) = startup_shared
                .config
                .read()
                .map(|c| {
                    (
                        c.device.ensure_normal_mode_on_start,
                        c.device.apply_lighting_on_start,
                        c.lighting.active_preset,
                    )
                })
                .unwrap_or((true, true, 0));
            if ensure_normal {
                startup_shared.lighting.set_device_mode(DeviceMode::Normal);
            }
            if apply_light {
                startup_shared.apply_preset_index(active_idx, false);
            }
        })
        .ok();

    let state_for_setup = shared.clone();
    let state_for_exit = shared.clone();

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            open_or_focus_settings_window(app);
        }))
        .manage(shared)
        .invoke_handler(tauri::generate_handler![
            get_config,
            save_config,
            probe_devices,
            apply_lighting_preset,
            set_brightness,
            set_normal_mode,
            get_remapping_enabled,
            set_remapping_enabled,
            get_startup_enabled,
            set_startup_enabled,
            get_elevation_status,
            set_elevated_startup_enabled,
            restart_as_admin,
            get_config_path,
        ])
        .setup(move |app| {
            if let Ok(mut g) = app_handle_slot.write() {
                *g = Some(app.handle().clone());
            }
            // Only create WebView2 window when not started with --minimized (keeps startup at ~4 MB)
            if !start_minimized {
                build_settings_window(app.handle());
            }

            let menu = build_tray_menu(app.handle(), &state_for_setup)?;
            let tray_state = state_for_setup.clone();
            let mut builder = TrayIconBuilder::with_id("main-tray")
                .tooltip("Rayzer Synapse Lite")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        open_or_focus_settings_window(tray.app_handle());
                    }
                })
                .on_menu_event(move |app, event| {
                    let id = event.id().as_ref();
                    if id == "open_settings" {
                        open_or_focus_settings_window(app);
                    } else if id == "toggle_remap" {
                        let next = !tray_state.remapper.is_enabled();
                        tray_state.remapper.set_enabled(next);
                        if let Some(tray) = app.tray_by_id("main-tray") {
                            if let Ok(m) = build_tray_menu(app, &tray_state) {
                                let _ = tray.set_menu(Some(m));
                            }
                        }
                    } else if let Some(rest) = id.strip_prefix("preset_") {
                        if let Ok(idx) = rest.parse::<usize>() {
                            let st = tray_state.clone();
                            std::thread::spawn(move || {
                                st.apply_preset_index(idx, true);
                            });
                        }
                    } else if let Some(rest) = id.strip_prefix("bright_") {
                        if let Ok(pct) = rest.parse::<u8>() {
                            let lighting = tray_state.lighting.clone();
                            std::thread::spawn(move || {
                                lighting.set_brightness(pct, "all");
                            });
                        }
                    } else if id == "quit" {
                        tray_state.remapper.stop();
                        app.exit(0);
                    }
                });

            if let Some(icon) = app.default_window_icon().cloned() {
                builder = builder.icon(icon);
            }
            let _ = builder.build(app)?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Rayzer Synapse Lite");

    app.run(move |_app_handle, event| {
        match event {
            // Closing the Settings window destroys WebView2 (reclaiming RAM) while keeping tray alive
            RunEvent::ExitRequested { api, code, .. } if code.is_none() => {
                api.prevent_exit();
            }
            RunEvent::Exit => {
                state_for_exit.remapper.stop();
            }
            _ => {}
        }
    });
}
