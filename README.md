<div align="center">

<h1>
  <img src="./docs/assets/logo.svg" alt="Rayzer Synapse Lite logo" width="44" height="44" align="center" />
  &nbsp;Rayzer Synapse Lite
</h1>

**Ultra-lightweight, open-source Windows companion for Razer mice — smart button remapping & direct USB HID RGB lighting without Razer Synapse.**

[![Latest Release](https://img.shields.io/github/v/release/PranavP2207/rayzer-synapse-lite?style=flat-square&color=44d62c)](https://github.com/PranavP2207/rayzer-synapse-lite/releases/latest)
[![Build Windows App](https://img.shields.io/github/actions/workflow/status/PranavP2207/rayzer-synapse-lite/build.yml?branch=main&style=flat-square)](https://github.com/PranavP2207/rayzer-synapse-lite/actions)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011%20x64-0078D6?style=flat-square)](https://github.com/PranavP2207/rayzer-synapse-lite/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](./LICENSE)

**~4 MB RAM in the system tray** · **100% offline** · **No accounts or telemetry** · **No kernel drivers**

<br />

<img src="./docs/assets/screenshot-buttons.png" alt="Rayzer Synapse Lite — Mouse Buttons & Interactive Map" width="820" />

</div>

---

## Screenshots

| RGB Lighting (Direct USB HID Protocol 2.5) | Settings, Administrator Mode & Startup |
| :---: | :---: |
| <img src="./docs/assets/screenshot-lighting.png" alt="RGB Lighting Editor" width="100%" /> | <img src="./docs/assets/screenshot-settings.png" alt="Settings & Administrator Mode" width="100%" /> |

---

## Why Rayzer Synapse Lite?

Official Razer Synapse installs multiple privileged background services, requires an account/cloud login, and routinely uses **200–500 MB of RAM** — even if all you want is to remap your side buttons and control your mouse LEDs.

**Rayzer Synapse Lite** is a native **Rust + Tauri v2** desktop app with a clean **`shadcn/ui`** interface that handles daily-driver mouse customization and direct USB HID lighting:

- **~4 MB background footprint:** Closing the Settings window (`X`) completely destroys the WebView2 UI while keeping the native Rust system tray and Win32 mouse hooks running. Launching silently at login (`--minimized`) never spawns WebView2 at all until you open Settings.
- **Zero-risk hardware stance:** Never flashes firmware, never writes onboard EEPROM/DPI memory, and never installs kernel drivers. Keeps your mouse safely in Normal (`0x00`) mode.
- **Built for real Windows multitasking:** Direct Win32 app switching, Z-order-safe multi-window cycling (including UWP/Store apps), Virtual Desktop navigation, per-app overrides, and optional UAC-free Administrator startup so bindings work over Task Manager and elevated apps.

---

## Download & Install (No Coding Required)

Grab the latest ready-to-run build from the **[GitHub Releases](https://github.com/PranavP2207/rayzer-synapse-lite/releases/latest)** page:

| Download | Best For | Details |
| :--- | :--- | :--- |
| **`Rayzer Synapse Lite_*_x64-setup.exe`** | **Most users (Recommended)** | Fast per-user NSIS installer (~1.5 MB), adds Start Menu shortcut & standard Windows Uninstall entry. |
| **`Rayzer Synapse Lite_*_x64_en-US.msi`** | **System-wide / IT installs** | Standard Microsoft Windows Installer package (~2.1 MB). |
| **`rayzer-synapse-lite.exe`** | **Portable / zero-install** | Standalone single `.exe` (~3.9 MB) — double-click and run from anywhere. |
| **`SHA256SUMS.txt`** | **Verification** | SHA-256 checksums generated automatically in GitHub Actions. |

> **Important before first launch:**
> 1. **Fully quit Razer Synapse** (from the system tray / Task Manager) before using USB HID lighting control so the two apps don't race over USB feature reports.
> 2. **Windows SmartScreen notice:** Because this is a free, community-maintained open-source release without a paid EV code-signing certificate, Windows SmartScreen may show *"Windows protected your PC"* on first launch. Click **More info → Run anyway**, or verify the binary hash against `SHA256SUMS.txt` (or build from source below).

---

## Features

### Mouse Button Remapping & Multitasking
- **Supported triggers:** `M4` (`xbutton1`), `M5` (`xbutton2`), Middle Click, Scroll Tilt Left / Right, and extra onboard keys `F13`–`F24`.
- **Smart Windows actions:**
  - **Switch to Previous App** — direct Win32 foreground switch with `Alt+Tab` fallback.
  - **Cycle Open Apps (Next / Prev)** — walks cleanly through all visible desktop & UWP windows (`DWMWA_CLOAKED`-aware) without bouncing between only two windows.
  - **Task View**, **Previous / Next Virtual Desktop**, and **Focus / Launch Specific App**.
  - **Custom Hotkey Recorder** — press any key combination to record, with optional **Hold mode** (push-to-talk / hold-to-peek).
  - **Media & Volume controls**, **Mouse actions** (double-click, middle-click, back, forward), and **Cycle RGB Preset**.
- **Per-App Overrides:** Customize or pass through buttons automatically depending on the active foreground `.exe` (e.g., disable M4 app-switching in a game or browser).
- **Live Click Test:** Physically pressing a mapped mouse button highlights it in real time on the interactive mouse diagram while Settings is open.

### Direct USB HID Lighting Control (Razer Protocol 2.5)
- **Effects:** Static, Breathing (single, dual, random), Spectrum Cycle, Wave (left/right, speed 1–4), Reactive (color + speed), and Off.
- **Brightness (0–100%)** with automatic brightness recovery when switching out of `Off`.
- **LED Zones:** All, Logo, Scroll Wheel, Underglow / Backlight, Left Side, Right Side.
- **Protocol cascade:** Automatically probes Transaction IDs (`0x1F`, `0x3F`, `0xFF`, `0x00`) and report sizes (`91 B` / `65 B`), cascading cleanly across Extended Chroma (`0x0F/0x02`), Classic Matrix (`0x03/0x0A`), and Classic LED (`0x03/0x00–0x02`).
- **Quick Tray Control:** Right-click the system tray icon to switch presets, adjust brightness, or pause remapping without opening Settings.

### System Integration & Administrator Mode
- **Work over Administrator windows:** Windows UIPI blocks non-elevated hooks whenever Task Manager, an Admin terminal, or an elevated game has focus. Open **Settings → Administrator Mode**:
  1. Click **Restart as Admin** (approves UAC once).
  2. Toggle **Start elevated at login (no UAC prompt)** to register a per-user Windows Task Scheduler logon task (`HighestAvailable`, runs on battery, no 72-hour timeout) — zero UAC prompts on future logins.
- **Dark / Light / System theme** built with `shadcn/ui` + Tailwind CSS v4 + Geist typography.
- **100% local config:** Stored atomically at `%APPDATA%\RayzerSynapseLite\config.json`.

---

## Comparison with Razer Synapse

| Capability | Razer Synapse | Rayzer Synapse Lite |
| :--- | :--- | :--- |
| Idle background RAM | ~200–500 MB (multiple services) | **~4 MB** (WebView2 exits on close) |
| Account / Cloud Login / Telemetry | Required / Background services | **None (100% offline)** |
| Button Remapping & Per-App Profiles | Yes | **Yes** (+ smart Win32 app cycling) |
| Direct RGB / LED Lighting Presets | Yes | **Yes** (Protocol 2.5 HID) |
| DPI / Polling Rate / Onboard Flash | Yes | Not included (read-only/safe HID stance) |
| Multi-step Timed Macros / Chroma Studio | Yes | Not included |

---

## Hardware Compatibility & Safety

- **Tested hardware:** Confirmed probing & remapping on **Razer DeathAdder Essential (`VID 0x1532`, `PID 0x0098`)**.
- **Single-color LED mice** (like DeathAdder Essential) only support Static, Breathing, Brightness, and Off on the Logo LED in hardware — multi-color effects (Spectrum, Wave, Reactive) require an RGB-capable Razer mouse.
- **Extra buttons (DPI / Clutch / Naga side grid):** In Normal (`0x00`) mode without Synapse, non-standard buttons don't emit standard Windows mouse messages. If your mouse has onboard memory, bind those extra buttons once to `F13`–`F24` and Rayzer Synapse Lite will intercept them cleanly via `WH_KEYBOARD_LL`.
- **Have another Razer mouse?** We'd love compatibility reports! Click **Probe** and share your mouse model, PID, firmware version, and what worked in [GitHub Issues](https://github.com/PranavP2207/rayzer-synapse-lite/issues).

---

## Build from Source

### Prerequisites (Windows 10/11)
- [Rust (MSVC toolchain)](https://rustup.rs/) + Visual Studio C++ Build Tools
- [Node.js 20+](https://nodejs.org/) (for building the `shadcn/ui` frontend)
- Microsoft Edge WebView2 Runtime (pre-installed on Windows 10/11)

```powershell
git clone https://github.com/PranavP2207/rayzer-synapse-lite.git
cd rayzer-synapse-lite
.\build.ps1
```

Build outputs:
- Portable binary: `target\release\rayzer-synapse-lite.exe`
- Installers: `target\release\bundle\nsis\` and `target\release\bundle\msi\`

### Verify Tests & Frontend (Any OS)

```bash
# Pure-Rust Protocol 2.5 & keycode unit tests (zero external crates)
cargo test -p razer-core

# Typecheck & build the shadcn/ui frontend
cd frontend
npm ci
npm run build
```

---

## Project Architecture

```text
├── crates/razer-core/   # Pure-Rust, zero-dependency Razer Protocol 2.5 & keycode library
├── src-tauri/           # Native Rust + Tauri v2 Windows backend (windows-sys HID, hooks, tray, Task Scheduler)
├── frontend/            # React + TypeScript + Vite + Tailwind v4 + shadcn/ui (radix-nova) desktop UI
├── .github/workflows/   # Automated Windows CI + GitHub Release pipeline
├── legacy-python/       # Earlier zero-dependency Python CLI prototype (handy for quick HID probing)
└── docs/                # Tech stack & contributor documentation
```

See [docs/TECH_STACK.md](docs/TECH_STACK.md) for deeper technical details.

---

## Contributing

Contributions, bug reports, and Razer mouse compatibility reports are very welcome!

1. Check existing [Issues](https://github.com/PranavP2207/rayzer-synapse-lite/issues) or open a new one with your mouse model, USB PID (shown in the sidebar after clicking **Probe**), and Windows version.
2. Fork the repository, create a feature branch, and run `cargo test -p razer-core` + `cd frontend && npm run build` before opening a Pull Request.
3. This repo includes the official `shadcn/ui` agent skill in `.agents/skills/shadcn/` — please follow its component & semantic token guidelines when modifying UI components.

---

## Disclaimer & License

**Disclaimer:** Rayzer Synapse Lite is an independent, community-built open-source project and is **not affiliated with, endorsed by, or sponsored by Razer Inc.** "Razer" and "Razer Synapse" are trademarks of Razer Inc.

Licensed under the [MIT License](./LICENSE).
