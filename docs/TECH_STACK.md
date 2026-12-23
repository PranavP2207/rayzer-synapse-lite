# Rayzer Synapse Lite — Tech Stack Report

## 1. Executive Summary

**Rayzer Synapse Lite** is a **zero-dependency Windows desktop utility** built with **Python 3 (standard library only)** + **native Win32 DLL bindings via `ctypes`** + **built-in `tkinter`/`ttk`** for its on-demand graphical Settings UI.

It requires **zero `pip install` packages**, **zero Node.js / Electron runtime**, **zero Razer cloud login**, and **zero vendor kernel/background services**.

---

## 2. Architecture Overview

The app deliberately uses a **two-process design** so the resident background process stays tiny (~10–15 MB RAM) and closing the Settings window frees 100% of UI memory immediately:

```mermaid
flowchart LR
    subgraph Resident["Background Process (razer_lite.pyw — ~10–15 MB RAM)"]
        Tray["win_tray.py (Win32 Shell_NotifyIconW)"]
        Hooks["win_mapper.py (WH_MOUSE_LL / WH_KEYBOARD_LL + SendInput + DWM)"]
        HID["win_hid.py + razer_protocol.py (Win32 hid.dll + setupapi.dll)"]
        Watch["DaemonApp (config.json 1s mtime watcher + single-instance mutex)"]
    end

    subgraph OnDemand["On-Demand UI Process (razer_lite.py ui — 0 MB when closed)"]
        UI["win_ui.py (tkinter / ttk dark Settings UI)"]
    end

    Config[("config.json (atomic temp+replace)")]
    Mouse["Razer USB Mouse (VID 0x1532, Protocol 2.5)"]

    Tray -->|"Double-click / Open Settings UI"| UI
    UI -->|"Atomic write"| Config
    Watch -->|"Auto hot-reload (<1s)"| Config
    Hooks -->|"Lock-free config read"| Watch
    HID <-->|"91B / 65B HID Feature Reports"| Mouse
    UI -->|"Live Apply / Probe"| HID
```

---

## 3. Layer-by-Layer Tech Stack

| Layer | Technology / API | Module(s) | Why It Was Chosen |
| --- | --- | --- | --- |
| **Core Language & Runtime** | **Python 3.10+ (stdlib only)** | All `.py` / `.pyw` files | Preinstalled or 1-click on Windows; zero external packages (`pip` not needed); fast iteration and clean cross-platform unit testing. |
| **Graphical Settings UI** | **`tkinter` + `ttk` (`clam` theme) + `Canvas` + `colorchooser`** | `win_ui.py` | Bundled with standard Windows Python; launches in <300 ms; runs in an isolated on-demand process so closing it returns all UI RAM to Windows. |
| **System Tray UI** | **Win32 `shell32.dll` (`Shell_NotifyIconW`) + `user32.dll` (`CreatePopupMenu`, `TrackPopupMenu`, `RegisterWindowMessageW("TaskbarCreated")`)** via `ctypes` | `win_tray.py` | Avoids pulling in `pystray`/`Pillow`/Qt; native Win32 V1 `NOTIFYICONDATAW` struct works on every Windows version and survives `explorer.exe` restarts. |
| **Mouse & Extra-Key Remapping** | **Win32 `user32.dll` (`SetWindowsHookExW` `WH_MOUSE_LL` / `WH_KEYBOARD_LL`, `SendInput` + `MapVirtualKeyW`)** via `ctypes` | `win_mapper.py` | Intercepts Mouse 4/5, Middle, Tilt Wheel, and F13–F24 with microsecond hook latency (actions run on a dedicated worker thread so hooks never time out). |
| **Smart App Switching** | **Win32 `user32.dll` (`EnumWindows`, `SetForegroundWindow`, `AttachThreadInput`) + `dwmapi.dll` (`DwmGetWindowAttribute` `DWMWA_CLOAKED`) + `kernel32.dll` (`QueryFullProcessImageNameW`)** | `win_mapper.py` | Switches directly between desktop & UWP apps, excludes cloaked/other-desktop frames, walks every open window without Z-order bouncing, and supports per-app overrides. |
| **Hardware Lighting Protocol** | **Razer Protocol 2.5** (91-byte & 65-byte Windows HID Feature Reports, XOR CRC, Extended Chroma `0x0F/0x02`, Classic Matrix `0x03/0x0A`, Classic LED `0x03/0x00–0x02`) | `razer_protocol.py` | Reverse-engineered directly from `RazerAppEngine` v4.0.896 (`Protocol/protocol25.js`, `UsbRzDeviceAction.js`). Pure Python — testable on Linux/macOS/Windows. |
| **USB HID Transport** | **Win32 `setupapi.dll` + `hid.dll` (`HidD_SetFeature`, `HidD_GetFeature`, `HidP_GetCaps`) + `kernel32.dll` (`CreateFileW`)** via `ctypes` | `win_hid.py` | Talks directly to Razer mice (`VID 0x1532`) without `hidapi` wheels, Zadig/WinUSB driver swaps, or Administrator elevation (tries `DesiredAccess=0` first with R/W fallback). |
| **Concurrency & Lifecycle** | `threading.RLock`, `queue.Queue`, Win32 named mutex (`CreateMutexW`), `subprocess.Popen`, `logging.FileHandler` | `razer_lite.py`, `win_hid.py`, `win_mapper.py` | Serializes USB HID feature exchanges (preventing buffer races), prevents duplicate instances, keeps hooks lock-free, and logs diagnostics to `razer_lite.log`. |
| **Configuration & Storage** | Plain **JSON** (`config.json`) with atomic writes (`tempfile.mkstemp` + `os.fsync` + `os.replace`) and 1s `st_mtime_ns` hot-reload | `razer_lite.py`, `config.json` | Human-readable, Git-friendly, crash-safe writes, and instant sync between the Settings UI and the background daemon. |
| **Windows Startup Integration** | Windows Batch + PowerShell WScript.Shell COM shortcut (`install_startup.bat`) + windowless `pythonw.exe` launcher (`razer_lite.pyw`) | `install_startup.bat`, `razer_lite.pyw` | Zero-console silent launch at login; skips the Windows Store `WindowsApps` stub `pythonw.exe`. |
| **Testing & QA** | Python built-in **`unittest`** + **`py_compile`** | `tests/test_razer_lite.py` | 19 fast unit tests (~40 ms) covering Protocol 2.5 bytes/CRCs, 65B/91B reports, HID reprobe & brightness recovery, Win32 struct sizes, Z-order cycling, UI state round-trips, and config schema validation. |
| **Agent Engineering Workflow** | **`.agents/skills/`** (27 Matt Pocock skills) + **`AGENTS.md`** + **`docs/agents/`** + GitHub Issues (`gh` CLI) | `.agents/`, `AGENTS.md`, `docs/agents/` | Standardized code review, TDD, bug diagnosis, specs, and GitHub issue triage. |

---

## 4. Comparison: Official Razer Synapse 4 (`RazerAppEngine`) vs. Rayzer Synapse Lite

| Dimension | Official `RazerAppEngine` v4.0.896 | **Rayzer Synapse Lite** |
| --- | --- | --- |
| **UI Runtime** | Electron + Chromium (`RazerAppEngine.exe`, 212 MB) loading remote web apps from `apps.razer.com` | Built-in `tkinter`/`ttk` (runs **only** when Settings UI is open; 0 MB when closed) |
| **App Package Size** | >350 MB installed (`app.asar` alone is 98.1 MB, 10,108 files) | **<100 KB** of Python source code (7 modules) |
| **Resident Memory** | Typically 250–600+ MB across Electron renderer/GPU/helper processes | **~10–15 MB** single `pythonw.exe` background process |
| **External Dependencies** | Node/Electron, 58 native `.node` addons, `mapping_engine.dll`, `simple_service.dll`, `SysUtilsNative.dll`, `RzEngineMon.exe`, `RzPowerTool.exe`, `RzSecurityTool.exe`, Sentry | **None** (Python 3 standard library + built-in Windows OS DLLs) |
| **Account / Internet** | Requires Razer ID / `apps.razer.com` hosted web app | **100% offline**, no login, no telemetry |
| **Scope** | Full Razer ecosystem (audio, Cortex, BLE, IoT, Wyvrn Haptics, Macros, Chroma Studio) | Focused strictly on **mouse button remapping (app switching/hotkeys/media)** and **mouse RGB lighting patterns** |

---

## 5. Key Trade-Offs & Potential Future Upgrades

### Current Trade-Offs
- **Requires Python 3 installed on Windows** (standard installer from python.org with `tcl/tk`, which is checked by default).
- **Non-standard Razer hardware buttons** (e.g., dedicated DPI or Clutch buttons that don't emit standard Windows mouse messages in Normal mode) need a one-time onboard mapping to `F13–F24` (or future raw-HID input capture).
- **Windows UIPI boundary:** Synthetic inputs from a standard (non-elevated) process cannot control an Administrator-elevated window (like Task Manager) unless run elevated.

### Natural Next Upgrade Paths (if ever needed)
1. **Single-file `.exe` distribution:** Package with `PyInstaller --noconsole --onefile` (or Nuitka) via GitHub Actions so it runs on any Windows PC without even installing Python.
2. **Ultra-minimal native binary (~2–4 MB RAM):** Rewrite the same 4 Win32 modules (`razer_protocol`, `win_hid`, `win_mapper`, `win_tray`) in **Rust (`windows-rs` + `egui`/`tray-icon`)** or **C# (.NET NativeAOT + WinUI/WPF)** if you ever want a standalone native executable with sub-5 MB memory usage.
3. **Interactive Hotkey Recorder widget:** Add a "Press keys to record..." capture button inside `win_ui.py`'s Hotkey editor so users don't even have to type `ctrl+shift+t`.
