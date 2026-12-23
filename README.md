# Rayzer Synapse Lite

A zero-dependency Windows utility that replaces the parts of Razer Synapse you actually need for your mouse — **button remapping (including smart app switching)** and **RGB lighting patterns** — without keeping the 200+ MB Electron `RazerAppEngine`, Razer cloud login, or background services running.

Built from static analysis of Razer Protocol 2.5 HID framing in `RazerAppEngine` v4.0.896 (`Protocol/protocol25.js` and `UsbRzDeviceAction.js`).

## What's Required vs. Not Required

| Component | Needed? | Why |
| --- | --- | --- |
| **Python 3 on Windows** (standard library only) | Yes | Zero `pip install` required — calls Win32 `hid.dll`, `setupapi.dll`, `user32.dll`, `dwmapi.dll`, `shell32.dll` directly via `ctypes`. |
| **USB HID Feature Reports (Protocol 2.5)** | Yes | Built into `razer_protocol.py` + `win_hid.py` (91-byte & 65-byte reports, Extended Chroma + Classic Matrix + Classic LED fallbacks). |
| **Win32 Low-Level Input Hook (`WH_MOUSE_LL`)** | Yes | Built into `win_mapper.py` (~10–15 MB RAM, ~0% CPU) for app switching, window cycling, hold/tap hotkeys, and media/mouse actions. |
| **Razer Synapse / `RazerAppEngine.exe` / Cloud Login / `mapping_engine.dll` / `RzEngineMon.exe`** | **No** | You can close Synapse and disable it from Windows Startup. |

## Quick Start (Windows)

1. Close Razer Synapse (and disable it in Task Manager → Startup Apps).
2. Launch the **graphical Settings UI** directly:
   ```powershell
   python razer_lite.py ui
   ```
   - **Mouse Buttons tab:** Click buttons directly on the mouse diagram, assign friendly actions (Switch App, Cycle Open Apps, Task View, Virtual Desktops, Focus App, Hold/Tap Hotkeys, Media, Mouse Actions, Cycle RGB), and manage per-app overrides.
   - **RGB Lighting tab:** Live preview bar, color picker + quick swatches, brightness slider, speed/direction, zone selector, and preset management.
   - **Settings & Startup tab:** One-click Windows Startup toggle, mouse-only filter, and quick links to `config.json` / `razer_lite.log`.
3. Launch the silent background tray daemon + mouse remapper:
   - Double-click **`razer_lite.pyw`** (no console window), or run `python razer_lite.py daemon`.
   - **Double-click the tray icon** (or right-click → **Open Settings UI...**) anytime to open the Settings window. Closing the Settings window exits the UI cleanly so it uses zero background UI memory while the tray remapper keeps running and auto-reloads saved changes within 1 second.
4. *(Optional)* Use the CLI directly for scripting or quick checks:
   ```powershell
   python razer_lite.py probe
   python razer_lite.py light static "#00FF88" --brightness 80
   python razer_lite.py light spectrum
   python razer_lite.py light breathing                     # random-color breathing
   python razer_lite.py light breathing "#00D8FF" "#AA00FF" # dual-color breathing
   python razer_lite.py light wave --direction right --speed 2
   python razer_lite.py light reactive "#FF2244" --speed 2
   python razer_lite.py light off
   python razer_lite.py brightness 60
   ```
5. *(Optional)* Auto-start silently on Windows login:
   - Click **Enable Windows Startup** in the Settings UI, or run `install_startup.bat` (remove anytime with `install_startup.bat uninstall`).

## Configuring Button Mappings (`config.json`)

Supported **triggers**:
- `xbutton1` (Mouse 4 / Back side button)
- `xbutton2` (Mouse 5 / Forward side button)
- `middle` (Scroll wheel click)
- `hwheel_left`, `hwheel_right` (Tilt wheel left/right)
- `f13` .. `f24` *(Tip: if your mouse has a DPI or Clutch/Sniper button, save it once to `F13` in onboard memory, close Synapse permanently, and bind `"f13"` here.)*

Supported **actions**:
- `{"type": "switch_app"}` — Switches directly to your previous desktop/UWP window (falls back to `Alt+Tab`)
- `{"type": "cycle_apps", "direction": "next"}` — Walks through *all* open visible windows (`next` or `prev`, including UWP apps, excluding cloaked/other-desktop frames)
- `{"type": "task_view"}` — Opens Windows Task View (`Win+Tab`)
- `{"type": "desktop_prev"}` / `{"type": "desktop_next"}` — Switches Windows Virtual Desktops
- `{"type": "focus_app", "exe": "Code.exe", "launch": ["code"]}` — Jumps directly to a named app (and optionally launches it)
- `{"type": "hotkey", "keys": "ctrl+shift+t"}` — Sends any key combination (add `"hold": true` to hold while the mouse button is pressed, e.g. Push-to-Talk or holding `alt+tab`)
- `{"type": "media", "command": "play_pause"}` — `play_pause`, `next`, `prev`, `stop`, `vol_up`, `vol_down`, `mute`
- `{"type": "mouse", "command": "double_click"}` — `double_click`, `middle_click`, `back`, `forward`
- `{"type": "lighting_next"}` — Cycles to the next RGB lighting preset right from your mouse
- `{"type": "passthrough"}` — Leaves default Windows behavior untouched

Per-app overrides go under `"per_app_bindings"` keyed by executable name (e.g. `"chrome.exe"`, `"Code.exe"`). Validate any edits with:
```powershell
python razer_lite.py check-config
```
