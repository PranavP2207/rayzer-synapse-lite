# Rayzer Synapse Lite — Tech Stack Report (Rust + Tauri v2)

## 1. Executive Summary

**Rayzer Synapse Lite** is a native Windows desktop app built with **Rust + Tauri v2** and a **zero-bundler HTML/CSS/JS frontend** (rendered via Windows' built-in Edge WebView2).

- **Background footprint (closed to tray):** ~5–8 MB RAM (closing the Settings window destroys WebView2 completely while keeping the Rust system tray and Win32 mouse remapper alive).
- **Standalone binary:** ~6–10 MB single native `.exe` (with optional NSIS/MSI installers), zero runtime installation required on Windows 10/11, zero Node/npm build dependencies.

---

## 2. Architecture Overview

```mermaid
flowchart LR
    subgraph Resident["Always-On Rust Core (~5–8 MB RAM)"]
        Tray["Tauri v2 TrayIconBuilder (Native Win32 Tray)"]
        Hooks["win_mapper.rs (WH_MOUSE_LL / WH_KEYBOARD_LL + SendInput + DWM)"]
        HID["win_hid.rs + razer-core (Win32 hid.dll + setupapi.dll)"]
        Startup["startup.rs (HKCU\\...\\Run Registry)"]
        Config["config.rs (Arc<RwLock<AppConfig>> + atomic JSON)"]
    end

    subgraph OnDemand["On-Demand Settings Window (0 MB when closed)"]
        WebView["Tauri WebviewWindow (Windows WebView2)"]
        UI["ui/ (Vanilla HTML5 + CSS + ES6 JS + Interactive SVG Mouse)"]
    end

    Mouse["Razer USB Mouse (VID 0x1532, Protocol 2.5)"]

    Tray -->|"Recreate / focus window"| WebView
    WebView <-->|"Tauri IPC invoke()"| Resident
    UI --- WebView
    HID <-->|"91B / 65B HID Feature Reports"| Mouse
```

---

## 3. Layer-by-Layer Tech Stack

| Layer | Technology | Location | Why Chosen |
| --- | --- | --- | --- |
| **Pure Hardware Protocol & Keycodes** | **Pure Rust (`razer-core`, zero external crates)** | `crates/razer-core/` | 91B/65B Razer Protocol 2.5 framing, XOR CRC verification, Extended Chroma + Classic LED fallbacks, and Win32 VK parser — compiles and tests offline on any OS in milliseconds. |
| **Desktop Shell & Tray** | **Tauri v2 (`tauri`, `tauri-plugin-single-instance`)** | `src-tauri/src/lib.rs` | Native Win32 tray menu, single-instance guard, destroy-WebView2-on-close lifecycle, and built-in NSIS/MSI bundling. |
| **Win32 Hardware & Input APIs** | **Microsoft `windows-sys` 0.59** | `src-tauri/src/win_hid.rs`, `win_mapper.rs`, `startup.rs` | Zero-overhead raw Win32 bindings for `SetupDi*`, `HidD_SetFeature`/`GetFeature`, `WH_MOUSE_LL`/`WH_KEYBOARD_LL`, `SendInput` + `MapVirtualKeyW`, `DwmGetWindowAttribute`, and `RegSetValueExW`. |
| **Settings UI** | **Zero-bundler HTML5 + Vanilla CSS + ES6 JS** | `ui/index.html`, `styles.css`, `app.js` | Web-grade matte dark polish, interactive SVG mouse diagram, live animated RGB preview, and interactive Hotkey Recorder with zero `npm install` / Vite bloat. |
| **Persistence** | **`serde` + `serde_json` + atomic temp+rename** | `src-tauri/src/config.rs` | Typed config stored in `%APPDATA%\RayzerSynapseLite\config.json` with lock-free `Arc<RwLock<AppConfig>>` hook reads. |
| **Packaging** | **`cargo tauri build` (`build.ps1`)** | `build.ps1`, `src-tauri/tauri.conf.json` | LTO + `opt-level = "s"` + `strip = true` produces a compact portable `.exe` and NSIS/MSI installers. |

---

## 4. Comparison vs. Official Razer Synapse 4 (`RazerAppEngine` v4.0.896)

| Dimension | Official `RazerAppEngine` v4.0.896 | **Rayzer Synapse Lite (Rust + Tauri v2)** |
| --- | --- | --- |
| **Runtime** | Electron + bundled Chromium (`212 MB` exe) + remote `apps.razer.com` | Native Rust binary + Windows built-in WebView2 (destroyed when closed) |
| **Disk Size** | >350 MB installed (`app.asar` alone is 98.1 MB) | **~6–10 MB** standalone `.exe` |
| **Tray RAM** | 250–600+ MB across Electron/helper processes | **~5–8 MB** resident Rust core |
| **Account / Cloud** | Required (`apps.razer.com` / Razer ID) | **100% offline**, zero telemetry |
| **Dependencies** | Electron, 58 `.node` addons, `mapping_engine.dll`, `RzEngineMon.exe`, etc. | **None** (uses only built-in Windows DLLs & WebView2) |
