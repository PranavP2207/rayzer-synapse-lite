#!/usr/bin/env python3
"""Rayzer Synapse Lite — lightweight Windows mouse remapper & USB HID lighting controller.

Features:
- Mouse button remapping (App Switching, Window Cycling, Task View, Virtual Desktops,
  Focus App, Hold/Tap Hotkeys, Media & Mouse Actions) with optional per-app overrides
- Direct USB HID Razer Protocol 2.5 lighting pattern & brightness control (zero Synapse required)
- Silent Windows system tray mode (zero pip dependencies; stdlib + ctypes only)
"""

from __future__ import annotations

import argparse
import copy
import ctypes
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from razer_protocol import DeviceMode, LightingPreset, VALID_EFFECTS
from win_hid import RazerLightingController, probe_razer_devices
from win_mapper import (
    MEDIA_ACTION_VK,
    SUPPORTED_ACTION_TYPES,
    SUPPORTED_MOUSE_COMMANDS,
    SUPPORTED_TRIGGERS,
    ActionDispatcher,
    MouseRemapper,
    parse_hotkey_combo,
)

APP_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = APP_DIR / "razer_lite.log"
log = logging.getLogger("razer_lite")

DEFAULT_CONFIG: Dict[str, Any] = {
    "device": {
        "product_id": None,
        "transaction_id": None,
        "mice_only": True,
        "apply_lighting_on_start": True,
        "ensure_normal_mode_on_start": True,
    },
    "bindings": {
        "xbutton1": {"type": "switch_app"},
        "xbutton2": {"type": "cycle_apps", "direction": "next"},
        "middle": {"type": "passthrough"},
        "hwheel_left": {"type": "passthrough"},
        "hwheel_right": {"type": "passthrough"},
        "f13": {"type": "lighting_next"},
    },
    "per_app_bindings": {},
    "lighting": {
        "active_preset": 0,
        "presets": [
            {"name": "Razer Green Static", "effect": "static", "color": "#00FF00", "brightness": 80, "zone": "all"},
            {"name": "Cyber Cyan Static", "effect": "static", "color": "#00D8FF", "brightness": 80, "zone": "all"},
            {"name": "Spectrum Cycle", "effect": "spectrum", "brightness": 80, "zone": "all"},
            {"name": "Random Breathing", "effect": "breathing", "brightness": 80, "zone": "all"},
            {"name": "Dual Breath (Cyan/Purple)", "effect": "breathing", "color": "#00D8FF", "color2": "#AA00FF", "brightness": 80, "zone": "all"},
            {"name": "RGB Wave", "effect": "wave", "direction": "right", "speed": 2, "brightness": 80, "zone": "all"},
            {"name": "Reactive Red", "effect": "reactive", "color": "#FF2244", "speed": 2, "brightness": 80, "zone": "all"},
            {"name": "Lights Off", "effect": "off", "brightness": 0, "zone": "all"},
        ],
    },
}


def setup_logging(verbose: bool = False) -> None:
    handlers: List[logging.Handler] = []
    try:
        handlers.append(logging.FileHandler(LOG_PATH, encoding="utf-8"))
    except OSError:
        pass
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
        force=True,
    )


def parse_optional_int(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        raise ValueError(f"Expected integer or hex string, got boolean {val!r}")
    if isinstance(val, int):
        return val
    return int(str(val).strip(), 0)


def load_config(path: Path) -> Dict[str, Any]:
    if not path.exists():
        save_config_atomic(path, DEFAULT_CONFIG)
        return copy.deepcopy(DEFAULT_CONFIG)

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Top-level config.json must be a JSON object")

    merged = copy.deepcopy(DEFAULT_CONFIG)
    for key, val in data.items():
        if key in ("device", "lighting"):
            continue
        merged[key] = val

    # Preserve omitted nested defaults without clobbering them first
    if isinstance(data.get("device"), dict):
        merged["device"].update(data["device"])
    if isinstance(data.get("lighting"), dict):
        merged["lighting"].update(data["lighting"])
    if not isinstance(merged.get("bindings"), dict):
        merged["bindings"] = {}
    if not isinstance(merged.get("per_app_bindings"), dict):
        merged["per_app_bindings"] = {}
    return merged


def save_config_atomic(path: Path, cfg: Dict[str, Any]) -> None:
    """Atomically write config.json via a sibling temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(cfg, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".config_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _validate_binding_map(prefix: str, mapping: Any, errors: List[str]) -> None:
    if not isinstance(mapping, dict):
        errors.append(f"{prefix}: expected JSON object")
        return
    for trigger, action in mapping.items():
        trig_lower = str(trigger).strip().lower()
        if trig_lower not in SUPPORTED_TRIGGERS:
            errors.append(f"{prefix}.{trigger}: unsupported trigger (valid: {sorted(SUPPORTED_TRIGGERS)})")
        if action is None:
            continue
        if not isinstance(action, dict):
            errors.append(f"{prefix}.{trigger}: action must be a JSON object")
            continue
        kind = str(action.get("type", "passthrough")).strip().lower()
        if kind not in SUPPORTED_ACTION_TYPES:
            errors.append(f"{prefix}.{trigger}: unsupported action type {kind!r}")
            continue
        if kind == "hotkey":
            try:
                parse_hotkey_combo(str(action.get("keys", "")))
            except ValueError as exc:
                errors.append(f"{prefix}.{trigger}: {exc}")
        elif kind == "media":
            cmd = str(action.get("command", "")).strip().lower()
            if cmd not in MEDIA_ACTION_VK:
                errors.append(f"{prefix}.{trigger}: unsupported media command {cmd!r}")
        elif kind == "mouse":
            cmd = str(action.get("command", "")).strip().lower()
            if cmd not in SUPPORTED_MOUSE_COMMANDS:
                errors.append(f"{prefix}.{trigger}: unsupported mouse command {cmd!r}")
        elif kind == "focus_app" and not str(action.get("exe", "")).strip():
            errors.append(f"{prefix}.{trigger}: focus_app requires non-empty 'exe'")


def validate_config(cfg: Dict[str, Any]) -> List[str]:
    """Validate full config schema, hotkeys, device IDs, and lighting presets."""
    errors: List[str] = []

    dev = cfg.get("device") or {}
    if not isinstance(dev, dict):
        errors.append("device: expected JSON object")
    else:
        for field in ("product_id", "transaction_id"):
            try:
                parse_optional_int(dev.get(field))
            except ValueError as exc:
                errors.append(f"device.{field}: {exc}")

    _validate_binding_map("bindings", cfg.get("bindings"), errors)

    per_app = cfg.get("per_app_bindings")
    if per_app is not None:
        if not isinstance(per_app, dict):
            errors.append("per_app_bindings: expected JSON object")
        else:
            for app_name, app_map in per_app.items():
                _validate_binding_map(f"per_app_bindings.{app_name}", app_map, errors)

    lighting = cfg.get("lighting") or {}
    presets = lighting.get("presets") if isinstance(lighting, dict) else None
    if not isinstance(presets, list):
        errors.append("lighting.presets: expected JSON array")
    else:
        for idx, preset in enumerate(presets):
            try:
                LightingPreset.from_dict(preset)
            except ValueError as exc:
                errors.append(f"lighting.presets[{idx}]: {exc}")

    return errors


def build_lighting_controller(cfg: Dict[str, Any]) -> RazerLightingController:
    dev_cfg = cfg.get("device") or {}
    return RazerLightingController(
        product_id=parse_optional_int(dev_cfg.get("product_id")),
        transaction_id=parse_optional_int(dev_cfg.get("transaction_id")),
        mice_only=bool(dev_cfg.get("mice_only", True)),
    )


def _acquire_single_instance_mutex() -> Optional[int]:
    """Prevent duplicate tray/hook instances on Windows via a named kernel mutex."""
    if sys.platform != "win32":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    ERROR_ALREADY_EXISTS = 183
    handle = kernel32.CreateMutexW(None, False, "Local\\RayzerSynapseLiteMutex")
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return 0  # Already running
    return int(handle)


class DaemonApp:
    """Owns daemon state, lock-free hook reads, atomic config persistence, and HID serialization."""

    def __init__(self, config_path: Path, initial_cfg: Dict[str, Any]):
        self.config_path = str(config_path)
        self._path = config_path
        self._lock = threading.Lock()
        self._config: Dict[str, Any] = initial_cfg
        self._preset_idx: int = int((initial_cfg.get("lighting") or {}).get("active_preset", 0))
        self._lighting: RazerLightingController = build_lighting_controller(initial_cfg)
        self._dispatcher = ActionDispatcher(on_lighting_next=self.cycle_lighting)
        self.remapper = MouseRemapper(get_config=self.get_config_snapshot, dispatcher=self._dispatcher)
        self._stopped = False
        self._stop_watch = threading.Event()
        self._ui_proc: Optional[subprocess.Popen] = None
        self._last_mtime_ns: int = self._read_mtime_ns()

    def _read_mtime_ns(self) -> int:
        try:
            return self._path.stat().st_mtime_ns
        except OSError:
            return 0

    def get_config_snapshot(self) -> Dict[str, Any]:
        # Pointer read under Python GIL — never blocks WH_MOUSE_LL on disk I/O
        return self._config

    def get_presets(self) -> List[dict]:
        return list((self._config.get("lighting") or {}).get("presets") or [])

    def get_active_preset_idx(self) -> int:
        with self._lock:
            return self._preset_idx

    def is_remapping_enabled(self) -> bool:
        return self.remapper.enabled

    def toggle_remapping(self) -> None:
        self.remapper.enabled = not self.remapper.enabled

    def open_settings_ui(self) -> None:
        """Launch the Settings UI in its own process so closing it frees all tkinter RAM."""
        with self._lock:
            if self._ui_proc is not None and self._ui_proc.poll() is None:
                return
            try:
                cmd = [sys.executable, str(APP_DIR / "razer_lite.py"), "ui", "--config", self.config_path]
                self._ui_proc = subprocess.Popen(cmd, cwd=str(APP_DIR))
            except OSError as exc:
                log.error("Failed to launch Settings UI: %s", exc)

    def start_config_watcher(self) -> None:
        """Watch config.json mtime every second and hot-reload when the Settings UI saves."""
        def _watch() -> None:
            while not self._stop_watch.wait(1.0):
                cur_mtime = self._read_mtime_ns()
                if cur_mtime and cur_mtime != self._last_mtime_ns:
                    self._last_mtime_ns = cur_mtime
                    self.reload_config()

        threading.Thread(target=_watch, daemon=True, name="config-watcher").start()

    def apply_preset_by_index(self, idx: int, *, persist: bool = True) -> None:
        with self._lock:
            presets = (self._config.get("lighting") or {}).get("presets") or []
            if not presets:
                return
            idx = idx % len(presets)
            changed = idx != self._preset_idx
            self._preset_idx = idx
            preset_dict = copy.deepcopy(presets[idx])
            lighting_ctrl = self._lighting
            cfg_to_save: Optional[Dict[str, Any]] = None
            if persist and changed:
                new_cfg = copy.deepcopy(self._config)
                new_cfg["lighting"]["active_preset"] = idx
                self._config = new_cfg
                cfg_to_save = new_cfg

        # Perform disk I/O and HID I/O completely outside self._lock
        if cfg_to_save is not None:
            try:
                save_config_atomic(self._path, cfg_to_save)
                self._last_mtime_ns = self._read_mtime_ns()
            except OSError as exc:
                log.warning("Failed to save active_preset: %s", exc)
        try:
            lighting_ctrl.apply_preset(preset_dict)
        except Exception as exc:
            log.warning("Failed to apply lighting preset %d: %s", idx, exc)

    def select_preset(self, idx: int) -> None:
        threading.Thread(target=self.apply_preset_by_index, args=(idx,), daemon=True).start()

    def cycle_lighting(self) -> None:
        next_idx = self.get_active_preset_idx() + 1
        self.apply_preset_by_index(next_idx, persist=True)

    def set_brightness(self, pct: int) -> None:
        with self._lock:
            lighting_ctrl = self._lighting
        threading.Thread(target=lighting_ctrl.set_brightness, args=(pct,), daemon=True).start()

    def reload_config(self) -> None:
        try:
            new_cfg = load_config(self._path)
            errs = validate_config(new_cfg)
            if errs:
                log.error("Config validation failed on reload: %s", "; ".join(errs))
                return
            new_ctrl = build_lighting_controller(new_cfg)
            with self._lock:
                self._config = new_cfg
                self._preset_idx = int((new_cfg.get("lighting") or {}).get("active_preset", 0))
                self._lighting = new_ctrl
                self._last_mtime_ns = self._read_mtime_ns()
            log.info("Reloaded config from %s", self._path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            log.error("Failed to reload config: %s", exc)

    def run_startup_hid_init(self) -> None:
        """Run startup mode + lighting sequentially in ONE thread (no USB HID race)."""
        dev_cfg = self._config.get("device") or {}
        if dev_cfg.get("ensure_normal_mode_on_start", True):
            self._lighting.set_device_mode(DeviceMode.NORMAL)
        if dev_cfg.get("apply_lighting_on_start", True):
            self.apply_preset_by_index(self.get_active_preset_idx(), persist=False)

    def shutdown(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._stop_watch.set()
        self.remapper.stop()


def cmd_probe(cfg: Dict[str, Any]) -> int:
    dev_cfg = cfg.get("device") or {}
    pid = parse_optional_int(dev_cfg.get("product_id"))
    mice_only = bool(dev_cfg.get("mice_only", True))
    devices = probe_razer_devices(product_id_filter=pid, mice_only=mice_only)
    if not devices:
        print("No Razer Protocol 2.5 HID control interfaces detected.")
        if sys.platform != "win32":
            print("(Note: USB HID probing only runs on Windows.)")
        return 1
    print(f"Found {len(devices)} Razer HID control interface(s):")
    for d in devices:
        kind = "mouse" if d.looks_like_mouse else "other"
        print(
            f"  - {d.product_name} [{kind}] | VID=0x{d.vendor_id:04X} PID=0x{d.product_id:04X} "
            f"| report={d.feature_report_len}B | tx=0x{d.transaction_id:02X} "
            f"| fw={d.firmware_version or 'unknown'} | probed={d.probed}"
        )
    return 0


def cmd_light(args: argparse.Namespace, cfg: Dict[str, Any]) -> int:
    ctrl = build_lighting_controller(cfg)
    preset = LightingPreset.from_dict(
        {
            "effect": args.effect,
            "color": args.color,
            "color2": args.color2,
            "direction": args.direction,
            "speed": args.speed,
            "zone": args.zone,
            "brightness": args.brightness,
        }
    )
    ok = ctrl.apply_preset(preset)
    print("Lighting updated." if ok else "Failed to update lighting (run 'probe' to check device).")
    return 0 if ok else 1


def cmd_brightness(args: argparse.Namespace, cfg: Dict[str, Any]) -> int:
    ctrl = build_lighting_controller(cfg)
    ok = ctrl.set_brightness(args.level, zone=args.zone)
    print(f"Brightness set to {args.level}%." if ok else "Failed to set brightness.")
    return 0 if ok else 1


def cmd_mode(args: argparse.Namespace, cfg: Dict[str, Any]) -> int:
    ctrl = build_lighting_controller(cfg)
    if args.mode == "get":
        res = ctrl.get_device_mode()
        if res is None:
            print("Could not query device mode.")
            return 1
        mode_name = {0: "normal (onboard)", 2: "factory", 3: "driver (synapse)"}.get(res[0], f"0x{res[0]:02X}")
        print(f"Device mode: {mode_name} (raw: 0x{res[0]:02X}, 0x{res[1]:02X})")
        return 0
    ok = ctrl.set_device_mode(DeviceMode.NORMAL)
    print("Device mode set to normal (onboard)." if ok else "Failed to set device mode.")
    return 0 if ok else 1


def cmd_daemon(config_path: Path, cfg: Dict[str, Any], no_tray: bool = False) -> int:
    if sys.platform != "win32":
        print("Daemon mode requires Windows.", file=sys.stderr)
        return 1

    mutex = _acquire_single_instance_mutex()
    if mutex == 0:
        log.info("Rayzer Synapse Lite is already running; exiting duplicate instance.")
        return 0

    errs = validate_config(cfg)
    if errs:
        log.error("Config validation errors: %s", "; ".join(errs))

    daemon = DaemonApp(config_path, cfg)
    daemon.start_config_watcher()
    threading.Thread(target=daemon.run_startup_hid_init, daemon=True, name="hid-startup").start()
    daemon.remapper.start()

    try:
        if no_tray:
            print("Rayzer Synapse Lite running (console mode). Press Ctrl+C to quit.")
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass
            return 0

        from win_tray import TrayApp

        tray = TrayApp(daemon)
        tray.run()
        return 0
    finally:
        daemon.shutdown()


def cmd_ui(config_path: Path) -> int:
    from win_ui import launch_settings_ui

    return launch_settings_ui(
        config_path,
        load_cfg_fn=load_config,
        save_cfg_fn=save_config_atomic,
        validate_cfg_fn=validate_config,
        build_ctrl_fn=build_lighting_controller,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="razer_lite",
        description="Lightweight Windows Razer mouse remapper & USB HID lighting controller (no Synapse required).",
    )
    parser.add_argument(
        "-c", "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.json (default: alongside razer_lite.py)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose debug logging")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("ui", help="Open the graphical Settings UI (Mouse Buttons, RGB Lighting, Startup)")
    sub.add_parser("probe", help="Detect connected Razer mouse HID control interface & firmware")

    p_daemon = sub.add_parser("daemon", help="Run background button remapper + system tray")
    p_daemon.add_argument("--no-tray", action="store_true", help="Run in console without system tray icon")

    cli_effects = [e for e in VALID_EFFECTS if e != "none"]
    p_light = sub.add_parser("light", help="Set mouse lighting pattern via USB HID")
    p_light.add_argument("effect", choices=cli_effects)
    p_light.add_argument("color", nargs="?", default=None, help="Primary hex color (e.g. #00FF88; omit for random breathing)")
    p_light.add_argument("color2", nargs="?", default=None, help="Secondary hex color for dual breathing")
    p_light.add_argument("--direction", default="right", choices=["left", "right"], help="Wave direction")
    p_light.add_argument("--speed", type=int, default=2, choices=[1, 2, 3, 4], help="Reactive/Wave speed (1=fast..4=slow)")
    p_light.add_argument("--zone", default="all", help="LED zone: all, logo, scroll, backlight, left, right")
    p_light.add_argument("--brightness", type=int, default=None, help="Optional brightness 0..100")

    p_br = sub.add_parser("brightness", help="Set mouse LED brightness (0..100)")
    p_br.add_argument("level", type=int, help="Brightness percentage 0..100")
    p_br.add_argument("--zone", default="all", help="LED zone: all, logo, scroll, backlight, left, right")

    p_mode = sub.add_parser("mode", help="Inspect device mode or restore normal (onboard) mode")
    p_mode.add_argument("mode", choices=["get", "normal"])

    sub.add_parser("check-config", help="Validate config.json without touching hardware")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(verbose=args.verbose)

    if args.command == "ui":
        return cmd_ui(args.config)

    try:
        cfg = load_config(args.config)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR loading {args.config}: {exc}", file=sys.stderr)
        return 1

    if args.command == "check-config":
        errs = validate_config(cfg)
        if errs:
            for e in errs:
                print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print(f"Config OK: {args.config}")
        return 0
    if args.command == "probe":
        return cmd_probe(cfg)
    if args.command == "light":
        return cmd_light(args, cfg)
    if args.command == "brightness":
        return cmd_brightness(args, cfg)
    if args.command == "mode":
        return cmd_mode(args, cfg)

    return cmd_daemon(args.config, cfg, no_tray=getattr(args, "no_tray", False))


if __name__ == "__main__":
    raise SystemExit(main())
