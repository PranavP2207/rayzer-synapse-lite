"""User-friendly zero-dependency Settings UI for Rayzer Synapse Lite (Python built-in tkinter/ttk).

Designed to run on demand (launched from the system tray or `python razer_lite.py ui`)
so closing the window returns all UI memory to Windows while the tiny tray daemon keeps
handling mouse remapping and lighting in the background.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from razer_protocol import DeviceMode, LightingPreset, parse_hex_color
from win_hid import RazerLightingController, probe_razer_devices
from win_mapper import (
    MEDIA_ACTION_VK,
    SUPPORTED_MOUSE_COMMANDS,
    parse_hotkey_combo,
)

# --- Friendly UI Metadata (platform-independent so unit tests can verify without a display) ---

BUTTON_CATALOG: List[Tuple[str, str, str]] = [
    ("xbutton1", "Side Back (Mouse 4)", "Lower thumb side button"),
    ("xbutton2", "Side Forward (Mouse 5)", "Upper thumb side button"),
    ("middle", "Scroll Click (Middle)", "Pressing the scroll wheel"),
    ("hwheel_left", "Tilt Wheel Left", "Pushing the scroll wheel left"),
    ("hwheel_right", "Tilt Wheel Right", "Pushing the scroll wheel right"),
    ("f13", "Extra Button 1 (F13)", "DPI / Clutch button saved as F13"),
    ("f14", "Extra Button 2 (F14)", "Extra onboard button saved as F14"),
    ("f15", "Extra Button 3 (F15)", "Extra onboard button saved as F15"),
]

ACTION_OPTIONS: List[Tuple[str, str]] = [
    ("passthrough", "Default (No Remap)"),
    ("switch_app", "Switch to Previous App (Alt+Tab)"),
    ("cycle_apps_next", "Cycle Open Apps (Next)"),
    ("cycle_apps_prev", "Cycle Open Apps (Previous)"),
    ("task_view", "Open Task View (Win+Tab)"),
    ("desktop_prev", "Previous Virtual Desktop"),
    ("desktop_next", "Next Virtual Desktop"),
    ("focus_app", "Focus / Launch Specific App"),
    ("hotkey", "Custom Hotkey Combo"),
    ("media", "Media / Volume Control"),
    ("mouse", "Mouse Action (Double Click / Back / Forward)"),
    ("lighting_next", "Cycle Mouse RGB Preset"),
]

ACTION_LABEL_BY_KEY = dict(ACTION_OPTIONS)
ACTION_KEY_BY_LABEL = {label: key for key, label in ACTION_OPTIONS}

MEDIA_LABELS: List[Tuple[str, str]] = [
    ("play_pause", "Play / Pause"),
    ("next", "Next Track"),
    ("prev", "Previous Track"),
    ("vol_up", "Volume Up"),
    ("vol_down", "Volume Down"),
    ("mute", "Mute Audio"),
    ("stop", "Stop"),
]

MOUSE_CMD_LABELS: List[Tuple[str, str]] = [
    ("double_click", "Double Click"),
    ("middle_click", "Middle Click"),
    ("back", "Browser Back"),
    ("forward", "Browser Forward"),
]

EFFECT_OPTIONS: List[Tuple[str, str]] = [
    ("static", "Static Color"),
    ("breathing", "Breathing"),
    ("spectrum", "Spectrum Cycle"),
    ("wave", "RGB Wave"),
    ("reactive", "Reactive Click"),
    ("off", "Lights Off"),
]

ZONE_OPTIONS: List[Tuple[str, str]] = [
    ("all", "All Zones"),
    ("logo", "Logo"),
    ("scroll", "Scroll Wheel"),
    ("backlight", "Underglow / Backlight"),
    ("left", "Left Side Strip"),
    ("right", "Right Side Strip"),
]

QUICK_COLORS: List[Tuple[str, str]] = [
    ("Razer Green", "#00FF00"),
    ("Cyber Cyan", "#00D8FF"),
    ("Electric Purple", "#AA00FF"),
    ("Crimson Red", "#FF2244"),
    ("Solar Amber", "#FFAA00"),
    ("Pure White", "#FFFFFF"),
    ("Hot Pink", "#FF33AA"),
    ("Deep Blue", "#2266FF"),
]

# Dark Razer-inspired palette
BG_DARK = "#111316"
BG_PANEL = "#181C20"
BG_CARD = "#20262C"
BG_INPUT = "#262D35"
BORDER = "#2F3842"
FG_TEXT = "#EEF2F6"
FG_MUTED = "#98A4B3"
ACCENT = "#44D62C"
ACCENT_HOVER = "#57E83F"
DANGER = "#E05260"


def action_dict_to_ui_state(action: Optional[dict]) -> Dict[str, Any]:
    """Convert a config.json action dict into friendly UI form fields."""
    if not action or not isinstance(action, dict):
        return {"ui_type": "passthrough", "keys": "", "hold": False, "exe": "", "launch": "", "media": "play_pause", "mouse": "double_click"}

    kind = str(action.get("type", "passthrough")).strip().lower()
    if kind in ("none", ""):
        kind = "passthrough"
    ui_type = kind
    if kind == "cycle_apps":
        direction = str(action.get("direction", "next")).lower()
        ui_type = "cycle_apps_prev" if direction in ("prev", "previous", "back") else "cycle_apps_next"
    elif ui_type not in ACTION_LABEL_BY_KEY:
        ui_type = "passthrough"

    launch = action.get("launch") or ""
    if isinstance(launch, list):
        launch = " ".join(str(x) for x in launch)

    return {
        "ui_type": ui_type,
        "keys": str(action.get("keys", "")),
        "hold": bool(action.get("hold", False)),
        "exe": str(action.get("exe", "")),
        "launch": str(launch),
        "media": str(action.get("command", "play_pause")).lower() if kind == "media" else "play_pause",
        "mouse": str(action.get("command", "double_click")).lower() if kind == "mouse" else "double_click",
    }


def ui_state_to_action_dict(state: Dict[str, Any]) -> Dict[str, Any]:
    """Convert UI form fields back into a validated config.json action dict."""
    ui_type = str(state.get("ui_type", "passthrough")).strip().lower()
    if ui_type == "passthrough":
        return {"type": "passthrough"}
    if ui_type == "cycle_apps_next":
        return {"type": "cycle_apps", "direction": "next"}
    if ui_type == "cycle_apps_prev":
        return {"type": "cycle_apps", "direction": "prev"}
    if ui_type in ("switch_app", "task_view", "desktop_prev", "desktop_next", "lighting_next"):
        return {"type": ui_type}
    if ui_type == "hotkey":
        keys = str(state.get("keys", "")).strip()
        parse_hotkey_combo(keys)  # raises ValueError on invalid combo
        out: Dict[str, Any] = {"type": "hotkey", "keys": keys}
        if state.get("hold"):
            out["hold"] = True
        return out
    if ui_type == "focus_app":
        exe = str(state.get("exe", "")).strip()
        if not exe:
            raise ValueError("Please enter an app executable name (e.g. chrome.exe or Code.exe).")
        out = {"type": "focus_app", "exe": exe}
        launch = str(state.get("launch", "")).strip()
        if launch:
            out["launch"] = launch
        return out
    if ui_type == "media":
        cmd = str(state.get("media", "play_pause")).strip().lower()
        if cmd not in MEDIA_ACTION_VK:
            raise ValueError(f"Unsupported media command: {cmd}")
        return {"type": "media", "command": cmd}
    if ui_type == "mouse":
        cmd = str(state.get("mouse", "double_click")).strip().lower()
        if cmd not in SUPPORTED_MOUSE_COMMANDS:
            raise ValueError(f"Unsupported mouse command: {cmd}")
        return {"type": "mouse", "command": cmd}
    raise ValueError(f"Unsupported action type: {ui_type}")


def summarize_action(action: Optional[dict]) -> str:
    """Short human-readable summary shown in the button overview list."""
    st = action_dict_to_ui_state(action)
    t = st["ui_type"]
    if t == "hotkey":
        suffix = " (Hold)" if st["hold"] else ""
        return f"Hotkey: {st['keys']}{suffix}"
    if t == "focus_app":
        return f"Focus: {st['exe']}"
    if t == "media":
        return f"Media: {dict(MEDIA_LABELS).get(st['media'], st['media'])}"
    if t == "mouse":
        return f"Mouse: {dict(MOUSE_CMD_LABELS).get(st['mouse'], st['mouse'])}"
    return ACTION_LABEL_BY_KEY.get(t, "Default (No Remap)")


def startup_shortcut_path() -> Optional[Path]:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "RayzerSynapseLite.lnk"


def launch_settings_ui(
    config_path: Path,
    *,
    load_cfg_fn: Callable[[Path], Dict[str, Any]],
    save_cfg_fn: Callable[[Path, Dict[str, Any]], None],
    validate_cfg_fn: Callable[[Dict[str, Any]], List[str]],
    build_ctrl_fn: Callable[[Dict[str, Any]], RazerLightingController],
) -> int:
    """Open the Tkinter Settings UI window (blocks until the user closes it)."""
    import tkinter as tk
    from tkinter import colorchooser, messagebox, simpledialog, ttk

    cfg = load_cfg_fn(config_path)
    lighting_ctrl = build_ctrl_fn(cfg)

    root = tk.Tk()
    root.title("Rayzer Synapse Lite — Mouse Controls & Lighting")
    root.geometry("920x640")
    root.minsize(840, 580)
    root.configure(bg=BG_DARK)

    # --- Theme & ttk Styles ---
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=BG_DARK, foreground=FG_TEXT, font=("Segoe UI", 10))
    style.configure("TFrame", background=BG_DARK)
    style.configure("Panel.TFrame", background=BG_PANEL)
    style.configure("Card.TFrame", background=BG_CARD)
    style.configure("TLabel", background=BG_DARK, foreground=FG_TEXT)
    style.configure("Panel.TLabel", background=BG_PANEL, foreground=FG_TEXT)
    style.configure("Card.TLabel", background=BG_CARD, foreground=FG_TEXT)
    style.configure("Muted.TLabel", background=BG_PANEL, foreground=FG_MUTED, font=("Segoe UI", 9))
    style.configure("Title.TLabel", background=BG_PANEL, foreground=FG_TEXT, font=("Segoe UI", 14, "bold"))
    style.configure("Section.TLabel", background=BG_PANEL, foreground=ACCENT, font=("Segoe UI", 10, "bold"))

    style.configure(
        "TNotebook",
        background=BG_DARK,
        borderwidth=0,
        tabmargins=[8, 6, 8, 0],
    )
    style.configure(
        "TNotebook.Tab",
        background=BG_PANEL,
        foreground=FG_MUTED,
        padding=[16, 8],
        font=("Segoe UI", 10, "bold"),
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", BG_CARD), ("active", "#242B33")],
        foreground=[("selected", ACCENT), ("active", FG_TEXT)],
    )

    style.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#0A0D0F",
        font=("Segoe UI", 10, "bold"),
        padding=[14, 7],
        borderwidth=0,
    )
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#2D4728")])

    style.configure(
        "Dark.TButton",
        background=BG_INPUT,
        foreground=FG_TEXT,
        padding=[12, 6],
        borderwidth=1,
        bordercolor=BORDER,
    )
    style.map("Dark.TButton", background=[("active", "#323B46")])

    style.configure(
        "Danger.TButton",
        background="#3B1E23",
        foreground="#FF99A3",
        padding=[10, 6],
        borderwidth=0,
    )
    style.map("Danger.TButton", background=[("active", DANGER), ("active", "#5A242D")])

    style.configure("TCombobox", fieldbackground=BG_INPUT, background=BG_INPUT, foreground=FG_TEXT, arrowcolor=FG_TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", BG_INPUT)], selectbackground=[("readonly", BG_INPUT)])
    style.configure("TEntry", fieldbackground=BG_INPUT, foreground=FG_TEXT, insertcolor=FG_TEXT)
    style.configure("TCheckbutton", background=BG_PANEL, foreground=FG_TEXT)
    style.map("TCheckbutton", background=[("active", BG_PANEL)])
    style.configure("TScale", background=BG_PANEL, troughcolor=BG_INPUT)

    # --- State Variables ---
    status_var = tk.StringVar(value="Ready — changes save to config.json and hot-reload automatically.")
    device_var = tk.StringVar(value="Mouse: Click 'Probe Mouse' to check USB HID connection")

    def set_status(msg: str) -> None:
        root.after(0, lambda: status_var.set(msg))

    def persist_config(notice: str = "Saved config.json (daemon auto-reloads within 1s).") -> bool:
        errs = validate_cfg_fn(cfg)
        if errs:
            messagebox.showerror("Invalid Configuration", "\n".join(errs), parent=root)
            return False
        try:
            save_cfg_fn(config_path, cfg)
            set_status(notice)
            return True
        except OSError as exc:
            messagebox.showerror("Save Failed", f"Could not write {config_path}:\n{exc}", parent=root)
            return False

    # --- Header Bar ---
    header = ttk.Frame(root, style="Panel.TFrame", padding=(16, 12))
    header.pack(fill="x")

    left_hdr = ttk.Frame(header, style="Panel.TFrame")
    left_hdr.pack(side="left", fill="x", expand=True)
    ttk.Label(left_hdr, text="RAYZER SYNAPSE LITE", style="Title.TLabel").pack(anchor="w")
    ttk.Label(left_hdr, textvariable=device_var, style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

    right_hdr = ttk.Frame(header, style="Panel.TFrame")
    right_hdr.pack(side="right")

    def do_probe() -> None:
        set_status("Probing Razer USB HID devices...")

        def _work() -> None:
            nonlocal lighting_ctrl
            lighting_ctrl = build_ctrl_fn(cfg)
            devs = lighting_ctrl.refresh()
            if not devs:
                msg = "No Razer mouse detected (USB HID probing requires Windows)"
                root.after(0, lambda: device_var.set(f"Mouse: {msg}"))
                set_status(msg)
            else:
                d = devs[0]
                info = f"{d.product_name} (PID 0x{d.product_id:04X}, FW {d.firmware_version or 'n/a'}, tx 0x{d.transaction_id:02X})"
                root.after(0, lambda: device_var.set(f"Mouse: {info}"))
                set_status(f"Detected {len(devs)} Razer HID control interface(s).")

        threading.Thread(target=_work, daemon=True).start()

    def do_normal_mode() -> None:
        set_status("Setting mouse to Normal (Onboard) mode...")

        def _work() -> None:
            ok = lighting_ctrl.set_device_mode(DeviceMode.NORMAL)
            set_status("Mouse set to Normal (Onboard) mode." if ok else "Could not update mouse mode (check Probe Mouse).")

        threading.Thread(target=_work, daemon=True).start()

    ttk.Button(right_hdr, text="Probe Mouse", style="Dark.TButton", command=do_probe).pack(side="left", padx=(0, 8))
    ttk.Button(right_hdr, text="Onboard Mode", style="Dark.TButton", command=do_normal_mode).pack(side="left")

    # --- Notebook Tabs ---
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=12, pady=(8, 4))

    # =========================================================================
    # TAB 1: MOUSE BUTTONS (KEY MAPPING)
    # =========================================================================
    tab_buttons = ttk.Frame(notebook, style="Panel.TFrame", padding=14)
    notebook.add(tab_buttons, text="  Mouse Buttons  ")

    # Top Profile Selector Row
    prof_row = ttk.Frame(tab_buttons, style="Panel.TFrame")
    prof_row.pack(fill="x", pady=(0, 10))
    ttk.Label(prof_row, text="Profile Scope:", style="Section.TLabel").pack(side="left", padx=(0, 8))

    profile_var = tk.StringVar(value="Global (All Apps)")
    profile_combo = ttk.Combobox(prof_row, textvariable=profile_var, state="readonly", width=26)
    profile_combo.pack(side="left", padx=(0, 8))

    def refresh_profile_list(select_name: Optional[str] = None) -> None:
        apps = sorted((cfg.get("per_app_bindings") or {}).keys())
        values = ["Global (All Apps)"] + apps
        profile_combo["values"] = values
        if select_name and select_name in values:
            profile_var.set(select_name)
        elif profile_var.get() not in values:
            profile_var.set("Global (All Apps)")

    def add_app_profile() -> None:
        exe = simpledialog.askstring(
            "Add Per-App Profile",
            "Enter the Windows executable name (e.g. chrome.exe, Code.exe, valorant.exe):",
            parent=root,
        )
        if not exe:
            return
        exe = exe.strip()
        if not exe.lower().endswith(".exe"):
            exe += ".exe"
        cfg.setdefault("per_app_bindings", {}).setdefault(exe, {})
        refresh_profile_list(select_name=exe)
        load_selected_button_into_form()
        set_status(f"Created per-app profile for {exe}. Click Save & Apply after editing.")

    def delete_app_profile() -> None:
        cur = profile_var.get()
        if cur == "Global (All Apps)":
            return
        if messagebox.askyesno("Remove Profile", f"Remove per-app overrides for {cur}?", parent=root):
            (cfg.get("per_app_bindings") or {}).pop(cur, None)
            refresh_profile_list("Global (All Apps)")
            load_selected_button_into_form()
            persist_config(f"Removed per-app profile for {cur}.")

    ttk.Button(prof_row, text="+ Add App Override", style="Dark.TButton", command=add_app_profile).pack(side="left", padx=(0, 6))
    ttk.Button(prof_row, text="Remove App", style="Danger.TButton", command=delete_app_profile).pack(side="left")

    # Split Pane: Left (Visual Mouse + Button List) | Right (Action Editor)
    btn_body = ttk.Frame(tab_buttons, style="Panel.TFrame")
    btn_body.pack(fill="both", expand=True)

    left_btn_col = ttk.Frame(btn_body, style="Panel.TFrame")
    left_btn_col.pack(side="left", fill="both", padx=(0, 14))

    # Interactive Mouse Diagram Canvas
    mouse_canvas = tk.Canvas(left_btn_col, width=250, height=230, bg=BG_CARD, highlightthickness=1, highlightbackground=BORDER)
    mouse_canvas.pack(fill="x", pady=(0, 8))

    # Draw stylized mouse silhouette + clickable hotspots
    mouse_canvas.create_oval(55, 18, 195, 212, fill="#161A1E", outline="#3A444F", width=2)
    mouse_canvas.create_line(125, 18, 125, 92, fill="#3A444F", width=2)
    mouse_canvas.create_line(58, 92, 192, 92, fill="#2A323B", width=1)
    # Razer logo glow dot (updated dynamically by Lighting tab too!)
    logo_glow_id = mouse_canvas.create_oval(113, 148, 137, 172, fill=ACCENT, outline="#10290C", width=2)

    hotspot_items: Dict[str, int] = {}
    selected_button_var = tk.StringVar(value="xbutton1")

    def _add_hotspot(trig: str, x1: int, y1: int, x2: int, y2: int, label: str) -> None:
        rect = mouse_canvas.create_rectangle(x1, y1, x2, y2, fill="#2A323B", outline="#4B5866", width=1)
        txt = mouse_canvas.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=label, fill=FG_TEXT, font=("Segoe UI", 8, "bold"))
        hotspot_items[trig] = rect
        for item in (rect, txt):
            mouse_canvas.tag_bind(item, "<Button-1>", lambda _e, t=trig: select_button(t))

    _add_hotspot("middle", 115, 36, 135, 76, "M")
    _add_hotspot("hwheel_left", 92, 46, 112, 66, "◄")
    _add_hotspot("hwheel_right", 138, 46, 158, 66, "►")
    _add_hotspot("xbutton2", 34, 82, 62, 114, "M5")
    _add_hotspot("xbutton1", 34, 120, 62, 152, "M4")
    _add_hotspot("f13", 107, 98, 143, 118, "F13")

    # Button Listbox
    btn_listbox = tk.Listbox(
        left_btn_col,
        width=36,
        height=9,
        bg=BG_CARD,
        fg=FG_TEXT,
        selectbackground="#294823",
        selectforeground=ACCENT,
        highlightthickness=1,
        highlightbackground=BORDER,
        relief="flat",
        font=("Segoe UI", 9),
        activestyle="none",
    )
    btn_listbox.pack(fill="both", expand=True)

    # Right Editor Card
    right_btn_col = ttk.Frame(btn_body, style="Card.TFrame", padding=16)
    right_btn_col.pack(side="left", fill="both", expand=True)

    btn_title_var = tk.StringVar()
    btn_desc_var = tk.StringVar()
    ttk.Label(right_btn_col, textvariable=btn_title_var, style="Card.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(right_btn_col, textvariable=btn_desc_var, background=BG_CARD, foreground=FG_MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 12))

    ttk.Label(right_btn_col, text="Assigned Function", background=BG_CARD, foreground=ACCENT, font=("Segoe UI", 9, "bold")).pack(anchor="w")
    action_label_var = tk.StringVar(value=ACTION_LABEL_BY_KEY["switch_app"])
    action_combo = ttk.Combobox(
        right_btn_col,
        textvariable=action_label_var,
        values=[lbl for _, lbl in ACTION_OPTIONS],
        state="readonly",
        width=40,
    )
    action_combo.pack(anchor="w", fill="x", pady=(4, 12))

    # Dynamic Sub-Options Container
    sub_opts_frame = ttk.Frame(right_btn_col, style="Card.TFrame")
    sub_opts_frame.pack(fill="x", pady=(0, 12))

    hotkey_var = tk.StringVar()
    hold_var = tk.BooleanVar(value=False)
    exe_var = tk.StringVar()
    launch_var = tk.StringVar()
    media_label_var = tk.StringVar(value=MEDIA_LABELS[0][1])
    mouse_cmd_label_var = tk.StringVar(value=MOUSE_CMD_LABELS[0][1])

    def rebuild_sub_options(*_args) -> None:
        for w in sub_opts_frame.winfo_children():
            w.destroy()
        ui_type = ACTION_KEY_BY_LABEL.get(action_label_var.get(), "passthrough")
        if ui_type == "hotkey":
            ttk.Label(sub_opts_frame, text="Key Combination (e.g. alt+tab, ctrl+shift+t, win+d):", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(sub_opts_frame, textvariable=hotkey_var).pack(fill="x", pady=(4, 8))
            chk = ttk.Checkbutton(
                sub_opts_frame,
                text="Hold keys down while mouse button is held (e.g. Push-to-Talk or Alt+Tab hold)",
                variable=hold_var,
            )
            chk.configure(style="TCheckbutton")
            chk.pack(anchor="w")
        elif ui_type == "focus_app":
            ttk.Label(sub_opts_frame, text="Target App Executable (e.g. chrome.exe, Code.exe, Discord.exe):", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(sub_opts_frame, textvariable=exe_var).pack(fill="x", pady=(4, 8))
            ttk.Label(sub_opts_frame, text="Optional Launch Command (if app is not running):", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(sub_opts_frame, textvariable=launch_var).pack(fill="x", pady=(4, 0))
        elif ui_type == "media":
            ttk.Label(sub_opts_frame, text="Media / Volume Command:", style="Card.TLabel").pack(anchor="w")
            ttk.Combobox(
                sub_opts_frame,
                textvariable=media_label_var,
                values=[lbl for _, lbl in MEDIA_LABELS],
                state="readonly",
            ).pack(fill="x", pady=(4, 0))
        elif ui_type == "mouse":
            ttk.Label(sub_opts_frame, text="Mouse Action:", style="Card.TLabel").pack(anchor="w")
            ttk.Combobox(
                sub_opts_frame,
                textvariable=mouse_cmd_label_var,
                values=[lbl for _, lbl in MOUSE_CMD_LABELS],
                state="readonly",
            ).pack(fill="x", pady=(4, 0))
        else:
            hints = {
                "switch_app": "Instantly jumps back and forth between your two most recently used windows.",
                "cycle_apps_next": "Walks forward through every open visible window (including UWP apps) without bouncing.",
                "cycle_apps_prev": "Walks backward through every open visible window.",
                "task_view": "Opens Windows Task View (Win+Tab) to pick any window or desktop.",
                "desktop_prev": "Switches to the Virtual Desktop on the left (Win+Ctrl+Left).",
                "desktop_next": "Switches to the Virtual Desktop on the right (Win+Ctrl+Right).",
                "lighting_next": "Cycles your Razer mouse to the next saved RGB lighting preset.",
                "passthrough": "Leaves this button untouched so Windows / apps receive the default click.",
            }
            ttk.Label(
                sub_opts_frame,
                text=hints.get(ui_type, ""),
                background=BG_CARD,
                foreground=FG_MUTED,
                wraplength=420,
            ).pack(anchor="w", pady=(4, 0))

    action_combo.bind("<<ComboboxSelected>>", rebuild_sub_options)

    def current_binding_map() -> Dict[str, Any]:
        prof = profile_var.get()
        if prof == "Global (All Apps)":
            return cfg.setdefault("bindings", {})
        return cfg.setdefault("per_app_bindings", {}).setdefault(prof, {})

    def refresh_button_list_ui() -> None:
        bmap = current_binding_map()
        cur_trig = selected_button_var.get()
        btn_listbox.delete(0, tk.END)
        sel_idx = 0
        for idx, (trig, friendly, _) in enumerate(BUTTON_CATALOG):
            summary = summarize_action(bmap.get(trig))
            btn_listbox.insert(tk.END, f" {friendly}  →  {summary}")
            if trig == cur_trig:
                sel_idx = idx
        btn_listbox.selection_clear(0, tk.END)
        btn_listbox.selection_set(sel_idx)
        for trig, rect_id in hotspot_items.items():
            is_sel = trig == cur_trig
            mouse_canvas.itemconfig(
                rect_id,
                fill="#2D5726" if is_sel else "#2A323B",
                outline=ACCENT if is_sel else "#4B5866",
                width=2 if is_sel else 1,
            )

    def load_selected_button_into_form() -> None:
        trig = selected_button_var.get()
        meta = next((b for b in BUTTON_CATALOG if b[0] == trig), BUTTON_CATALOG[0])
        btn_title_var.set(meta[1])
        btn_desc_var.set(f"{meta[2]}  (trigger key: '{meta[0]}')")

        st = action_dict_to_ui_state(current_binding_map().get(trig))
        action_label_var.set(ACTION_LABEL_BY_KEY.get(st["ui_type"], ACTION_LABEL_BY_KEY["passthrough"]))
        hotkey_var.set(st["keys"])
        hold_var.set(st["hold"])
        exe_var.set(st["exe"])
        launch_var.set(st["launch"])
        media_label_var.set(dict(MEDIA_LABELS).get(st["media"], MEDIA_LABELS[0][1]))
        mouse_cmd_label_var.set(dict(MOUSE_CMD_LABELS).get(st["mouse"], MOUSE_CMD_LABELS[0][1]))
        rebuild_sub_options()
        refresh_button_list_ui()

    def select_button(trig: str) -> None:
        selected_button_var.set(trig)
        load_selected_button_into_form()

    def on_listbox_select(_evt) -> None:
        sel = btn_listbox.curselection()
        if sel:
            select_button(BUTTON_CATALOG[sel[0]][0])

    btn_listbox.bind("<<ListboxSelect>>", on_listbox_select)
    profile_combo.bind("<<ComboboxSelected>>", lambda _e: load_selected_button_into_form())

    def save_current_button() -> None:
        media_key = {lbl: k for k, lbl in MEDIA_LABELS}.get(media_label_var.get(), "play_pause")
        mouse_key = {lbl: k for k, lbl in MOUSE_CMD_LABELS}.get(mouse_cmd_label_var.get(), "double_click")
        try:
            action_dict = ui_state_to_action_dict(
                {
                    "ui_type": ACTION_KEY_BY_LABEL.get(action_label_var.get(), "passthrough"),
                    "keys": hotkey_var.get(),
                    "hold": hold_var.get(),
                    "exe": exe_var.get(),
                    "launch": launch_var.get(),
                    "media": media_key,
                    "mouse": mouse_key,
                }
            )
        except ValueError as exc:
            messagebox.showerror("Invalid Binding", str(exc), parent=root)
            return

        trig = selected_button_var.get()
        current_binding_map()[trig] = action_dict
        refresh_button_list_ui()
        persist_config(f"Saved '{trig}' → {summarize_action(action_dict)}.")

    btn_actions_row = ttk.Frame(right_btn_col, style="Card.TFrame")
    btn_actions_row.pack(side="bottom", fill="x", pady=(12, 0))
    ttk.Button(btn_actions_row, text="Save & Apply Button", style="Accent.TButton", command=save_current_button).pack(side="right")

    # =========================================================================
    # TAB 2: MOUSE LIGHTING (RGB PATTERNS)
    # =========================================================================
    tab_light = ttk.Frame(notebook, style="Panel.TFrame", padding=14)
    notebook.add(tab_light, text="  RGB Lighting  ")

    light_left = ttk.Frame(tab_light, style="Panel.TFrame")
    light_left.pack(side="left", fill="y", padx=(0, 14))
    ttk.Label(light_left, text="Saved Lighting Presets", style="Section.TLabel").pack(anchor="w", pady=(0, 6))

    preset_listbox = tk.Listbox(
        light_left,
        width=28,
        height=16,
        bg=BG_CARD,
        fg=FG_TEXT,
        selectbackground="#294823",
        selectforeground=ACCENT,
        highlightthickness=1,
        highlightbackground=BORDER,
        relief="flat",
        font=("Segoe UI", 9),
        activestyle="none",
    )
    preset_listbox.pack(fill="both", expand=True, pady=(0, 8))

    preset_btn_row = ttk.Frame(light_left, style="Panel.TFrame")
    preset_btn_row.pack(fill="x")

    light_right = ttk.Frame(tab_light, style="Card.TFrame", padding=16)
    light_right.pack(side="left", fill="both", expand=True)

    # Preview Banner
    preview_canvas = tk.Canvas(light_right, height=34, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER)
    preview_canvas.pack(fill="x", pady=(0, 12))

    preset_name_var = tk.StringVar(value="Razer Green Static")
    effect_label_var = tk.StringVar(value="Static Color")
    color1_var = tk.StringVar(value="#00FF00")
    color2_var = tk.StringVar(value="#AA00FF")
    random_breath_var = tk.BooleanVar(value=False)
    dual_breath_var = tk.BooleanVar(value=False)
    brightness_var = tk.IntVar(value=80)
    direction_var = tk.StringVar(value="right")
    speed_var = tk.IntVar(value=2)
    zone_label_var = tk.StringVar(value="All Zones")

    EFFECT_KEY_BY_LABEL = {lbl: k for k, lbl in EFFECT_OPTIONS}
    EFFECT_LABEL_BY_KEY = dict(EFFECT_OPTIONS)
    ZONE_KEY_BY_LABEL = {lbl: k for k, lbl in ZONE_OPTIONS}
    ZONE_LABEL_BY_KEY = dict(ZONE_OPTIONS)

    # Row 1: Preset Name & Effect
    row_ne = ttk.Frame(light_right, style="Card.TFrame")
    row_ne.pack(fill="x", pady=(0, 10))
    f_name = ttk.Frame(row_ne, style="Card.TFrame")
    f_name.pack(side="left", fill="x", expand=True, padx=(0, 10))
    ttk.Label(f_name, text="Preset Name", style="Card.TLabel").pack(anchor="w")
    ttk.Entry(f_name, textvariable=preset_name_var).pack(fill="x", pady=(3, 0))

    f_eff = ttk.Frame(row_ne, style="Card.TFrame")
    f_eff.pack(side="left", fill="x", expand=True)
    ttk.Label(f_eff, text="Lighting Pattern", style="Card.TLabel").pack(anchor="w")
    eff_combo = ttk.Combobox(f_eff, textvariable=effect_label_var, values=[lbl for _, lbl in EFFECT_OPTIONS], state="readonly")
    eff_combo.pack(fill="x", pady=(3, 0))

    # Row 2: Color Pickers & Quick Swatches
    color_row = ttk.Frame(light_right, style="Card.TFrame")
    color_row.pack(fill="x", pady=(0, 10))

    swatch1 = tk.Label(color_row, width=4, bg="#00FF00", relief="solid", bd=1)
    swatch1.pack(side="left", padx=(0, 6))
    ttk.Entry(color_row, textvariable=color1_var, width=10).pack(side="left", padx=(0, 6))

    def pick_color(target_var: tk.StringVar) -> None:
        initial = target_var.get() if target_var.get().startswith("#") else "#00FF00"
        _, hex_val = colorchooser.askcolor(color=initial, title="Choose Mouse LED Color", parent=root)
        if hex_val:
            target_var.set(hex_val.upper())
            update_lighting_preview()

    ttk.Button(color_row, text="Pick Color 1", style="Dark.TButton", command=lambda: pick_color(color1_var)).pack(side="left", padx=(0, 14))

    swatch2 = tk.Label(color_row, width=4, bg="#AA00FF", relief="solid", bd=1)
    swatch2.pack(side="left", padx=(0, 6))
    ttk.Entry(color_row, textvariable=color2_var, width=10).pack(side="left", padx=(0, 6))
    ttk.Button(color_row, text="Pick Color 2", style="Dark.TButton", command=lambda: pick_color(color2_var)).pack(side="left")

    # Quick Color Palette Row
    palette_row = ttk.Frame(light_right, style="Card.TFrame")
    palette_row.pack(fill="x", pady=(0, 10))
    ttk.Label(palette_row, text="Quick Colors:", background=BG_CARD, foreground=FG_MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))
    for cname, chex in QUICK_COLORS:
        chip = tk.Button(
            palette_row,
            bg=chex,
            activebackground=chex,
            width=2,
            height=1,
            bd=1,
            relief="flat",
            cursor="hand2",
            command=lambda h=chex: (color1_var.set(h), random_breath_var.set(False), update_lighting_preview()),
        )
        chip.pack(side="left", padx=2)

    # Breathing Options Row
    breath_row = ttk.Frame(light_right, style="Card.TFrame")
    breath_row.pack(fill="x", pady=(0, 10))
    ttk.Checkbutton(
        breath_row, text="Random colors (Breathing)", variable=random_breath_var,
        command=lambda: (dual_breath_var.set(False) if random_breath_var.get() else None, update_lighting_preview()),
    ).pack(side="left", padx=(0, 14))
    ttk.Checkbutton(
        breath_row, text="Dual color (Breathing)", variable=dual_breath_var,
        command=lambda: (random_breath_var.set(False) if dual_breath_var.get() else None, update_lighting_preview()),
    ).pack(side="left")

    # Brightness Slider Row
    br_row = ttk.Frame(light_right, style="Card.TFrame")
    br_row.pack(fill="x", pady=(0, 10))
    br_label_var = tk.StringVar(value="Brightness: 80%")
    ttk.Label(br_row, textvariable=br_label_var, style="Card.TLabel", width=16).pack(side="left")
    ttk.Scale(
        br_row,
        from_=0,
        to=100,
        orient="horizontal",
        variable=brightness_var,
        command=lambda v: (br_label_var.set(f"Brightness: {int(float(v))}%"), update_lighting_preview()),
    ).pack(side="left", fill="x", expand=True)

    # Zone / Speed / Direction Row
    extra_row = ttk.Frame(light_right, style="Card.TFrame")
    extra_row.pack(fill="x", pady=(0, 12))

    f_zone = ttk.Frame(extra_row, style="Card.TFrame")
    f_zone.pack(side="left", fill="x", expand=True, padx=(0, 8))
    ttk.Label(f_zone, text="LED Zone", style="Card.TLabel").pack(anchor="w")
    ttk.Combobox(f_zone, textvariable=zone_label_var, values=[lbl for _, lbl in ZONE_OPTIONS], state="readonly").pack(fill="x", pady=(3, 0))

    f_dir = ttk.Frame(extra_row, style="Card.TFrame")
    f_dir.pack(side="left", fill="x", expand=True, padx=(0, 8))
    ttk.Label(f_dir, text="Wave Direction", style="Card.TLabel").pack(anchor="w")
    ttk.Combobox(f_dir, textvariable=direction_var, values=["right", "left"], state="readonly").pack(fill="x", pady=(3, 0))

    f_spd = ttk.Frame(extra_row, style="Card.TFrame")
    f_spd.pack(side="left", fill="x", expand=True)
    ttk.Label(f_spd, text="Speed (1 Fast – 4 Slow)", style="Card.TLabel").pack(anchor="w")
    ttk.Combobox(f_spd, textvariable=speed_var, values=[1, 2, 3, 4], state="readonly").pack(fill="x", pady=(3, 0))

    def update_lighting_preview(*_args) -> None:
        c1 = color1_var.get().strip()
        c2 = color2_var.get().strip()
        try:
            r1, g1, b1 = parse_hex_color(c1)
            hex1 = f"#{r1:02X}{g1:02X}{b1:02X}"
            swatch1.configure(bg=hex1)
        except ValueError:
            hex1 = "#44D62C"
        try:
            r2, g2, b2 = parse_hex_color(c2)
            hex2 = f"#{r2:02X}{g2:02X}{b2:02X}"
            swatch2.configure(bg=hex2)
        except ValueError:
            hex2 = "#AA00FF"

        eff = EFFECT_KEY_BY_LABEL.get(effect_label_var.get(), "static")
        preview_canvas.delete("all")
        w = max(preview_canvas.winfo_width(), 440)
        if eff == "off" or brightness_var.get() == 0:
            preview_canvas.create_rectangle(0, 0, w, 34, fill="#14181C", outline="")
            preview_canvas.create_text(w // 2, 17, text="LEDs OFF", fill=FG_MUTED, font=("Segoe UI", 9, "bold"))
            mouse_canvas.itemconfig(logo_glow_id, fill="#22282E")
        elif eff in ("spectrum", "wave"):
            rainbow = ("#FF2244", "#FF8800", "#FFEE00", "#00FF44", "#00D8FF", "#4466FF", "#AA00FF")
            seg = w / len(rainbow)
            for i, col in enumerate(rainbow):
                preview_canvas.create_rectangle(i * seg, 0, (i + 1) * seg + 1, 34, fill=col, outline="")
            preview_canvas.create_text(w // 2, 17, text=f"{eff.upper()} ({brightness_var.get()}%)", fill="#0A0D0F", font=("Segoe UI", 9, "bold"))
            mouse_canvas.itemconfig(logo_glow_id, fill="#00D8FF")
        elif eff == "breathing" and dual_breath_var.get():
            preview_canvas.create_rectangle(0, 0, w // 2, 34, fill=hex1, outline="")
            preview_canvas.create_rectangle(w // 2, 0, w, 34, fill=hex2, outline="")
            preview_canvas.create_text(w // 2, 17, text=f"DUAL BREATH ({brightness_var.get()}%)", fill="#0A0D0F", font=("Segoe UI", 9, "bold"))
            mouse_canvas.itemconfig(logo_glow_id, fill=hex1)
        else:
            fill_c = "#00D8FF" if (eff == "breathing" and random_breath_var.get()) else hex1
            preview_canvas.create_rectangle(0, 0, w, 34, fill=fill_c, outline="")
            label_txt = "RANDOM BREATHING" if (eff == "breathing" and random_breath_var.get()) else eff.upper()
            preview_canvas.create_text(w // 2, 17, text=f"{label_txt} ({brightness_var.get()}%)", fill="#0A0D0F", font=("Segoe UI", 9, "bold"))
            mouse_canvas.itemconfig(logo_glow_id, fill=fill_c)

    eff_combo.bind("<<ComboboxSelected>>", update_lighting_preview)
    preview_canvas.bind("<Configure>", update_lighting_preview)

    def build_preset_dict_from_form() -> Dict[str, Any]:
        eff = EFFECT_KEY_BY_LABEL.get(effect_label_var.get(), "static")
        data: Dict[str, Any] = {
            "name": preset_name_var.get().strip() or f"{eff.title()} Preset",
            "effect": eff,
            "brightness": int(brightness_var.get()),
            "zone": ZONE_KEY_BY_LABEL.get(zone_label_var.get(), "all"),
            "direction": direction_var.get(),
            "speed": int(speed_var.get()),
        }
        if eff in ("static", "reactive"):
            data["color"] = color1_var.get().strip()
        elif eff == "breathing" and not random_breath_var.get():
            data["color"] = color1_var.get().strip()
            if dual_breath_var.get():
                data["color2"] = color2_var.get().strip()
        # Validate immediately via LightingPreset
        LightingPreset.from_dict(data)
        return data

    selected_preset_idx = [int((cfg.get("lighting") or {}).get("active_preset", 0))]

    def refresh_preset_listbox() -> None:
        presets = (cfg.get("lighting") or {}).get("presets") or []
        active_idx = int((cfg.get("lighting") or {}).get("active_preset", 0))
        preset_listbox.delete(0, tk.END)
        for i, p in enumerate(presets):
            marker = "● " if i == active_idx else "   "
            preset_listbox.insert(tk.END, f"{marker}{p.get('name', f'Preset {i + 1}')}")
        if presets:
            idx = max(0, min(selected_preset_idx[0], len(presets) - 1))
            selected_preset_idx[0] = idx
            preset_listbox.selection_clear(0, tk.END)
            preset_listbox.selection_set(idx)

    def load_preset_into_form(idx: int) -> None:
        presets = (cfg.get("lighting") or {}).get("presets") or []
        if not (0 <= idx < len(presets)):
            return
        selected_preset_idx[0] = idx
        p = presets[idx]
        preset_name_var.set(p.get("name", f"Preset {idx + 1}"))
        eff = str(p.get("effect", "static")).lower()
        effect_label_var.set(EFFECT_LABEL_BY_KEY.get(eff, "Static Color"))
        has_c1 = bool(p.get("color"))
        has_c2 = bool(p.get("color2"))
        color1_var.set(p.get("color") or "#00FF00")
        color2_var.set(p.get("color2") or "#AA00FF")
        random_breath_var.set(eff == "breathing" and not has_c1)
        dual_breath_var.set(eff == "breathing" and has_c1 and has_c2)
        br = int(p.get("brightness", 80))
        brightness_var.set(br)
        br_label_var.set(f"Brightness: {br}%")
        direction_var.set(str(p.get("direction", "right")))
        speed_var.set(int(p.get("speed", 2)))
        zone_label_var.set(ZONE_LABEL_BY_KEY.get(str(p.get("zone", "all")).lower(), "All Zones"))
        update_lighting_preview()

    def on_preset_select(_evt) -> None:
        sel = preset_listbox.curselection()
        if sel:
            load_preset_into_form(sel[0])

    preset_listbox.bind("<<ListboxSelect>>", on_preset_select)

    def add_new_preset() -> None:
        presets = cfg.setdefault("lighting", {}).setdefault("presets", [])
        presets.append({"name": f"Custom Preset {len(presets) + 1}", "effect": "static", "color": "#00FF00", "brightness": 80, "zone": "all"})
        selected_preset_idx[0] = len(presets) - 1
        refresh_preset_listbox()
        load_preset_into_form(selected_preset_idx[0])

    def delete_preset() -> None:
        presets = cfg.setdefault("lighting", {}).setdefault("presets", [])
        if len(presets) <= 1:
            messagebox.showinfo("Cannot Delete", "Keep at least one lighting preset.", parent=root)
            return
        idx = selected_preset_idx[0]
        presets.pop(idx)
        cfg["lighting"]["active_preset"] = min(cfg["lighting"].get("active_preset", 0), len(presets) - 1)
        selected_preset_idx[0] = max(0, idx - 1)
        refresh_preset_listbox()
        load_preset_into_form(selected_preset_idx[0])
        persist_config("Deleted lighting preset.")

    ttk.Button(preset_btn_row, text="+ New", style="Dark.TButton", command=add_new_preset).pack(side="left", fill="x", expand=True, padx=(0, 4))
    ttk.Button(preset_btn_row, text="Delete", style="Danger.TButton", command=delete_preset).pack(side="left", fill="x", expand=True)

    def apply_lighting_live(save_too: bool) -> None:
        try:
            preset_dict = build_preset_dict_from_form()
        except ValueError as exc:
            messagebox.showerror("Invalid Lighting Preset", str(exc), parent=root)
            return

        if save_too:
            presets = cfg.setdefault("lighting", {}).setdefault("presets", [])
            idx = selected_preset_idx[0]
            if 0 <= idx < len(presets):
                presets[idx] = preset_dict
            else:
                presets.append(preset_dict)
                idx = len(presets) - 1
            cfg["lighting"]["active_preset"] = idx
            refresh_preset_listbox()
            if not persist_config(f"Saved & applying '{preset_dict['name']}'..."):
                return
        else:
            set_status(f"Applying '{preset_dict['name']}' live to mouse...")

        def _work() -> None:
            ok = lighting_ctrl.apply_preset(preset_dict)
            set_status(
                f"Applied '{preset_dict['name']}' to mouse."
                if ok
                else "Saved preset (mouse not detected on USB HID — run Probe Mouse on Windows)."
            )

        threading.Thread(target=_work, daemon=True).start()

    light_btn_row = ttk.Frame(light_right, style="Card.TFrame")
    light_btn_row.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Button(light_btn_row, text="Apply Live", style="Dark.TButton", command=lambda: apply_lighting_live(save_too=False)).pack(side="right", padx=(8, 0))
    ttk.Button(light_btn_row, text="Save & Apply Preset", style="Accent.TButton", command=lambda: apply_lighting_live(save_too=True)).pack(side="right")

    # =========================================================================
    # TAB 3: SETTINGS & STARTUP
    # =========================================================================
    tab_settings = ttk.Frame(notebook, style="Panel.TFrame", padding=18)
    notebook.add(tab_settings, text="  Settings & Startup  ")

    dev_cfg = cfg.get("device") or {}
    mice_only_var = tk.BooleanVar(value=bool(dev_cfg.get("mice_only", True)))
    apply_on_start_var = tk.BooleanVar(value=bool(dev_cfg.get("apply_lighting_on_start", True)))
    normal_on_start_var = tk.BooleanVar(value=bool(dev_cfg.get("ensure_normal_mode_on_start", True)))
    pid_var = tk.StringVar(value="" if dev_cfg.get("product_id") is None else str(dev_cfg.get("product_id")))
    tx_var = tk.StringVar(value="" if dev_cfg.get("transaction_id") is None else str(dev_cfg.get("transaction_id")))

    ttk.Label(tab_settings, text="Device & Startup Behavior", style="Section.TLabel").pack(anchor="w", pady=(0, 8))
    ttk.Checkbutton(tab_settings, text="Only control Razer mice (skip Razer keyboards/headsets when Product ID is blank)", variable=mice_only_var).pack(anchor="w", pady=3)
    ttk.Checkbutton(tab_settings, text="Automatically apply active RGB lighting preset on startup", variable=apply_on_start_var).pack(anchor="w", pady=3)
    ttk.Checkbutton(tab_settings, text="Ensure Normal (Onboard) mouse mode on startup", variable=normal_on_start_var).pack(anchor="w", pady=3)

    adv_row = ttk.Frame(tab_settings, style="Panel.TFrame")
    adv_row.pack(fill="x", pady=(14, 14))
    f_pid = ttk.Frame(adv_row, style="Panel.TFrame")
    f_pid.pack(side="left", padx=(0, 16))
    ttk.Label(f_pid, text="Optional Product ID override (e.g. 0x0084)", style="Panel.TLabel").pack(anchor="w")
    ttk.Entry(f_pid, textvariable=pid_var, width=28).pack(anchor="w", pady=(4, 0))

    f_tx = ttk.Frame(adv_row, style="Panel.TFrame")
    f_tx.pack(side="left")
    ttk.Label(f_tx, text="Optional Transaction ID override (e.g. 0x1F)", style="Panel.TLabel").pack(anchor="w")
    ttk.Entry(f_tx, textvariable=tx_var, width=28).pack(anchor="w", pady=(4, 0))

    def save_device_settings() -> None:
        cfg.setdefault("device", {})
        cfg["device"]["mice_only"] = bool(mice_only_var.get())
        cfg["device"]["apply_lighting_on_start"] = bool(apply_on_start_var.get())
        cfg["device"]["ensure_normal_mode_on_start"] = bool(normal_on_start_var.get())
        cfg["device"]["product_id"] = pid_var.get().strip() or None
        cfg["device"]["transaction_id"] = tx_var.get().strip() or None
        persist_config("Saved device settings.")

    ttk.Button(tab_settings, text="Save Device Settings", style="Accent.TButton", command=save_device_settings).pack(anchor="w", pady=(0, 18))

    ttk.Label(tab_settings, text="Windows Startup & Diagnostics", style="Section.TLabel").pack(anchor="w", pady=(0, 8))
    startup_status_var = tk.StringVar()

    def refresh_startup_status() -> None:
        sc = startup_shortcut_path()
        if sys.platform != "win32" or sc is None:
            startup_status_var.set("Windows Startup toggle is available when running on Windows.")
        elif sc.exists():
            startup_status_var.set(f"Auto-start is ENABLED ({sc.name})")
        else:
            startup_status_var.set("Auto-start is disabled.")

    def run_startup_bat(uninstall: bool) -> None:
        if sys.platform != "win32":
            messagebox.showinfo("Windows Only", "Run install_startup.bat on Windows to configure auto-start.", parent=root)
            return
        bat = config_path.resolve().parent / "install_startup.bat"
        if not bat.exists():
            messagebox.showerror("Missing File", f"Could not find {bat}", parent=root)
            return
        cmd = ["cmd.exe", "/c", str(bat)] + (["uninstall"] if uninstall else [])
        res = subprocess.run(cmd, capture_output=True, text=True)
        refresh_startup_status()
        if res.returncode == 0:
            set_status("Removed from Windows Startup." if uninstall else "Installed into Windows Startup.")
        else:
            messagebox.showerror("Startup Setup Failed", res.stdout + "\n" + res.stderr, parent=root)

    def open_file_safe(path: Path) -> None:
        if sys.platform == "win32" and path.exists():
            try:
                os.startfile(str(path))
            except OSError as exc:
                messagebox.showerror("Open Failed", str(exc), parent=root)
        else:
            messagebox.showinfo("File Path", str(path), parent=root)

    ttk.Label(tab_settings, textvariable=startup_status_var, style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
    util_row = ttk.Frame(tab_settings, style="Panel.TFrame")
    util_row.pack(anchor="w")
    ttk.Button(util_row, text="Enable Windows Startup", style="Dark.TButton", command=lambda: run_startup_bat(False)).pack(side="left", padx=(0, 8))
    ttk.Button(util_row, text="Disable Startup", style="Danger.TButton", command=lambda: run_startup_bat(True)).pack(side="left", padx=(0, 14))
    ttk.Button(util_row, text="Open config.json", style="Dark.TButton", command=lambda: open_file_safe(config_path)).pack(side="left", padx=(0, 8))
    ttk.Button(util_row, text="Open Log File", style="Dark.TButton", command=lambda: open_file_safe(config_path.resolve().parent / "razer_lite.log")).pack(side="left")

    # --- Bottom Status Bar ---
    status_bar = ttk.Frame(root, style="Panel.TFrame", padding=(14, 7))
    status_bar.pack(fill="x", side="bottom")
    ttk.Label(status_bar, textvariable=status_var, style="Muted.TLabel").pack(side="left")
    ttk.Label(status_bar, text="Closing this window keeps the tray remapper running.", style="Muted.TLabel").pack(side="right")

    # --- Initialize UI state ---
    refresh_profile_list("Global (All Apps)")
    load_selected_button_into_form()
    refresh_preset_listbox()
    load_preset_into_form(selected_preset_idx[0])
    refresh_startup_status()
    if sys.platform == "win32":
        root.after(250, do_probe)

    root.mainloop()
    return 0
