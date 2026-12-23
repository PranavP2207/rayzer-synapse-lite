# Rayzer Synapse Lite

A lightweight native **Rust + Tauri v2** Windows desktop app that replaces the parts of Razer Synapse you actually use for your mouse — **button remapping (smart app switching, hold/tap hotkeys, media, per-app profiles)** and **direct USB HID RGB lighting patterns** — without running the 200+ MB Electron `RazerAppEngine`, Razer cloud login, or vendor background services.

When you close the Settings window, Tauri destroys the WebView2 window completely so background memory drops to **~5–8 MB** while the native Rust system tray and Win32 mouse hooks stay active.

## Architecture

- **`crates/razer-core/`** — Pure-Rust, zero-dependency Razer Protocol 2.5 engine (91-byte & 65-byte HID Feature Reports, XOR CRC verification, Extended Chroma `0x0F/0x02`, Classic Matrix `0x03/0x0A`, Classic LED `0x03/0x00–0x02`, and Win32 virtual-key parser).
- **`src-tauri/`** — Native Rust + Tauri v2 Windows backend using Microsoft's `windows-sys` crate:
  - `win_hid.rs` — Direct Win32 `setupapi`/`hid.dll` USB HID controller (no admin needed, auto-reprobe on sleep/unplug, mouse-first selection, brightness recovery after Off).
  - `win_mapper.rs` — Native `WH_MOUSE_LL` / `WH_KEYBOARD_LL` (F13–F24) remapper, `SendInput` with hardware scan codes, `DwmGetWindowAttribute` cloaked-window filtering (UWP-friendly), and non-oscillating `cycle_apps`.
  - `startup.rs` — Native Windows Registry (`HKCU\...\Run`) auto-start toggle (`--minimized`).
  - `lib.rs` — Native system tray menu, single-instance guard, and destroy-on-close WebView2 window lifecycle.
- **`ui/`** — Zero-bundler HTML5 / CSS / JS settings UI (no `npm install` needed!) with an interactive SVG mouse diagram, live RGB preview, color picker + quick swatches, interactive Hotkey Recorder, and per-app profile editor.
- **`legacy-python/`** — Earlier zero-dependency Python prototype (preserved if you ever want to run quick CLI tests like `python legacy-python/razer_lite.py probe` before building Rust).

## Build on Windows

Prerequisites: [Rust (MSVC toolchain)](https://rustup.rs/) + Windows 10/11 (WebView2 is already built in). No Node.js or `npm install` required.

```powershell
git clone https://github.com/PranavP2207/rayzer-synapse-lite.git
cd rayzer-synapse-lite
.\build.ps1
```

Outputs:
- **Portable `.exe`:** `target\release\rayzer-synapse-lite.exe`
- **Windows Installers:** `target\release\bundle\nsis\` and `target\release\bundle\msi\`

Or run directly in dev mode:
```powershell
cd src-tauri
cargo tauri dev
```

## Verify Locally (Any OS)

```bash
# Pure-Rust Protocol 2.5 & keycode unit tests (zero external crates)
rustc --edition=2021 --test crates/razer-core/src/lib.rs -D warnings -o /tmp/razer_core_tests && /tmp/razer_core_tests

# Frontend syntax check
node --check ui/app.js
```

See [docs/TECH_STACK.md](docs/TECH_STACK.md) for the full architecture and tech stack breakdown.
