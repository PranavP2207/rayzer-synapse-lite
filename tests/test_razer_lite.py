"""Comprehensive unit tests for Rayzer Synapse Lite (protocol, HID, mapper, tray struct, config)."""

import ctypes
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import razer_lite
from razer_protocol import (
    REPORT_SIZE_ALT,
    REPORT_SIZE_WIN,
    DeviceMode,
    LedId,
    LightingPreset,
    ParsedResponse,
    ProtocolStatus,
    StorageMode,
    cmd_chroma_brightness,
    cmd_chroma_effect,
    cmd_classic_effect,
    cmd_classic_led_state,
    cmd_get_firmware_version,
    cmd_set_device_mode,
    compute_crc,
    parse_hex_color,
    parse_response,
)
from win_hid import RazerHidDeviceInfo, RazerLightingController, select_target_devices
from win_mapper import (
    VK_MAP,
    ActionDispatcher,
    parse_hotkey_combo,
    resolve_binding_for_app,
)
from win_tray import NOTIFYICONDATAW_V1


class TestRazerProtocol25(unittest.TestCase):
    """Cross-checks packet bytes against RazerAppEngine's Protocol/protocol25.js rules."""

    def test_set_device_mode_matches_razer_protocol25_js(self):
        pkt = cmd_set_device_mode(DeviceMode.NORMAL, 0x00, transaction_id=0x1F)
        self.assertEqual(len(pkt), REPORT_SIZE_WIN)
        self.assertEqual(pkt[0], 0x00)
        self.assertEqual((pkt[6], pkt[7], pkt[8]), (2, 0, 4))
        self.assertEqual(pkt[9], 0x00)
        self.assertEqual(pkt[89], compute_crc(pkt[1:]))

    def test_65_byte_report_framing_and_parsing(self):
        pkt = cmd_get_firmware_version(0x3F, report_size=REPORT_SIZE_ALT)
        self.assertEqual(len(pkt), REPORT_SIZE_ALT)
        rx = bytearray(pkt)
        rx[1] = ProtocolStatus.SUCCESS
        rx[9] = 2
        rx[10] = 5
        rx[63] = compute_crc(rx[1:])
        resp = parse_response(bytes(rx))
        self.assertTrue(resp.ok)
        self.assertTrue(resp.crc_valid)
        self.assertEqual(resp.arguments, bytes([2, 5]))

    def test_chroma_effects_including_random_breathing_and_wave_speed(self):
        pkt_static = cmd_chroma_effect("static", color=(0x12, 0x34, 0x56), transaction_id=0x3F)
        self.assertEqual((pkt_static[7], pkt_static[8]), (15, 2))
        self.assertEqual(list(pkt_static[9:18]), [1, 0, 1, 0, 0, 1, 0x12, 0x34, 0x56])

        pkt_rand = cmd_chroma_effect("breathing", color=None)
        self.assertEqual(list(pkt_rand[9:15]), [1, 0, 2, 0, 0, 0])

        pkt_dual = cmd_chroma_effect("breathing", color=(1, 2, 3), color2=(4, 5, 6))
        self.assertEqual(list(pkt_dual[9:21]), [1, 0, 2, 2, 0, 2, 1, 2, 3, 4, 5, 6])

        pkt_wave_fast = cmd_chroma_effect("wave", direction="left", speed=1)
        self.assertEqual(list(pkt_wave_fast[9:15]), [1, 0, 4, 2, 0x14, 0])

        with self.assertRaises(ValueError):
            cmd_chroma_effect("breathing", color=None, color2=(1, 2, 3))

    def test_classic_matrix_and_non_matrix_led_state(self):
        pkt = cmd_classic_effect("spectrum", transaction_id=0xFF)
        self.assertEqual((pkt[7], pkt[8]), (3, 10))
        self.assertEqual(pkt[9], 0x04)

        led_on = cmd_classic_led_state(True, led_id=LedId.LOGO)
        # protocol25.js setLedState checks [3, 0]
        self.assertEqual((led_on[7], led_on[8]), (3, 0))
        self.assertEqual(list(led_on[9:12]), [1, int(LedId.LOGO), 1])

    def test_parse_response_rejects_bad_crc(self):
        rx = bytearray(cmd_get_firmware_version(0x1F))
        rx[1] = ProtocolStatus.SUCCESS
        rx[9] = 1
        rx[10] = 4
        rx[89] = compute_crc(rx[1:]) ^ 0xFF  # corrupt CRC
        resp = parse_response(bytes(rx))
        self.assertFalse(resp.crc_valid)
        self.assertFalse(resp.ok)

    def test_parse_hex_color_strict_validation(self):
        self.assertEqual(parse_hex_color("#00FF88"), (0, 255, 136))
        self.assertEqual(parse_hex_color("ff00aa"), (255, 0, 170))
        self.assertEqual(parse_hex_color("10, 20, 30"), (10, 20, 30))
        for bad in ("#12345", "-10000", "+10000", " 10000", "-1,2,3", "300,0,0", "GGGGGG"):
            with self.assertRaises(ValueError, msg=f"Should reject {bad!r}"):
                parse_hex_color(bad)

    def test_lighting_preset_validation(self):
        p = LightingPreset.from_dict({"effect": "breathing", "brightness": 50})
        self.assertIsNone(p.color)
        self.assertEqual(p.brightness, 50)
        with self.assertRaises(ValueError):
            LightingPreset.from_dict({"effect": "rainbow_bogus"})
        with self.assertRaises(ValueError):
            LightingPreset.from_dict({"effect": "static", "brightness": True})


class TestHidController(unittest.TestCase):
    def test_mouse_prioritization_excludes_keyboards_by_default(self):
        kb = RazerHidDeviceInfo("p1", 0x1532, 0x024E, 1, "Razer BlackWidow V3 Keyboard", 91, 0x01, 0x06)
        mouse = RazerHidDeviceInfo("p2", 0x1532, 0x0084, 1, "Razer DeathAdder V2", 91, 0x01, 0x02)
        selected = select_target_devices([kb, mouse], product_id_filter=None, mice_only=True)
        self.assertEqual([d.product_id for d in selected], [0x0084])

    def test_reprobe_on_failure_and_brightness_recovery_after_off(self):
        dev1 = RazerHidDeviceInfo("dev1", 0x1532, 0x0084, 1, "Razer Viper", 91, 0x01, 0x02, transaction_id=0x1F)
        dev2 = RazerHidDeviceInfo("dev2", 0x1532, 0x0084, 1, "Razer Viper", 91, 0x01, 0x02, transaction_id=0x3F)
        probe_calls = []
        sent_cmds = []

        def fake_prober():
            probe_calls.append(1)
            return [dev1] if len(probe_calls) == 1 else [dev2]

        def fake_sender(path, pkt, **kwargs):
            sent_cmds.append((path, pkt[7], pkt[8], pkt[9:15]))
            if path == "dev1":
                return None  # stale/unplugged handle fails every command
            return ParsedResponse(ProtocolStatus.SUCCESS, pkt[2], 2, pkt[7], pkt[8], b"\x00\x00", True)

        ctrl = RazerLightingController(prober=fake_prober, sender=fake_sender)
        # First device 'dev1' fails all fallbacks -> automatic reprobe finds 'dev2' and succeeds
        self.assertTrue(ctrl.apply_preset({"effect": "off", "brightness": 0}))
        self.assertGreaterEqual(len(probe_calls), 2)

        # Next preset omits brightness -> controller must automatically restore brightness > 0
        sent_cmds.clear()
        self.assertTrue(ctrl.apply_preset({"effect": "spectrum"}))
        cmd_pairs = [(c, i) for _, c, i, _ in sent_cmds]
        self.assertIn((0x0F, 0x04), cmd_pairs)  # brightness restored
        self.assertIn((0x0F, 0x02), cmd_pairs)  # spectrum applied


class TestMapperAndTrayAndConfig(unittest.TestCase):
    def test_notifyicondata_v1_struct_size_is_win32_valid(self):
        # Exact Win32 V1 NOTIFYICONDATAW size: 168 bytes on 64-bit, 152 bytes on 32-bit (with 2-byte wchar on Windows)
        # On Linux wchar_t is 4 bytes, so assert field count and szTip length == 64 (not 128).
        field_names = [name for name, _ in NOTIFYICONDATAW_V1._fields_]
        self.assertEqual(
            field_names,
            ["cbSize", "hWnd", "uID", "uFlags", "uCallbackMessage", "hIcon", "szTip"],
        )
        self.assertEqual(NOTIFYICONDATAW_V1._fields_[-1][1]._length_, 64)

    def test_cycle_apps_walks_all_windows_without_oscillating(self):
        # Simulate Windows EnumWindows returning current Z-order (active window moves to front)
        z_order = [(100, "a.exe"), (200, "b.exe"), (300, "c.exe")]
        activated = []
        now = [10.0]

        def lister():
            return list(z_order)

        def get_fg():
            return z_order[0][0]

        def activate(hwnd):
            activated.append(hwnd)
            idx = next(i for i, (h, _) in enumerate(z_order) if h == hwnd)
            z_order.insert(0, z_order.pop(idx))
            return True

        disp = ActionDispatcher(
            window_lister=lister,
            foreground_getter=get_fg,
            window_activator=activate,
            clock=lambda: now[0],
        )
        disp.execute({"type": "cycle_apps", "direction": "next"})
        now[0] += 0.4
        disp.execute({"type": "cycle_apps", "direction": "next"})
        now[0] += 0.4
        disp.execute({"type": "cycle_apps", "direction": "next"})
        # Must visit 200 -> 300 -> 100, NOT oscillate 200 -> 100 -> 200
        self.assertEqual(activated, [200, 300, 100])

    def test_hotkey_combo_parsing_and_numpad(self):
        self.assertEqual(parse_hotkey_combo("alt+tab"), [VK_MAP["alt"], VK_MAP["tab"]])
        self.assertEqual(parse_hotkey_combo("Ctrl + Num5"), [VK_MAP["ctrl"], VK_MAP["num5"]])
        with self.assertRaises(ValueError):
            parse_hotkey_combo("ctrl+nonexistentkey")

    def test_case_insensitive_triggers_and_null_app_map(self):
        cfg = {
            "bindings": {"XButton1": {"type": "switch_app"}},
            "per_app_bindings": {
                "Broken.exe": None,
                "Code.exe": {"XButton1": {"type": "passthrough"}},
            },
        }
        self.assertEqual(resolve_binding_for_app(cfg, "xbutton1", "broken.exe"), {"type": "switch_app"})
        self.assertIsNone(resolve_binding_for_app(cfg, "xbutton1", "code.exe"))

    def test_load_config_preserves_nested_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "partial.json"
            p.write_text(json.dumps({"device": {"product_id": "0x0084"}, "lighting": {"active_preset": 2}}), encoding="utf-8")
            cfg = razer_lite.load_config(p)
            self.assertEqual(cfg["device"]["product_id"], "0x0084")
            self.assertTrue(cfg["device"]["apply_lighting_on_start"])  # preserved from DEFAULT_CONFIG
            self.assertEqual(cfg["lighting"]["active_preset"], 2)
            self.assertGreater(len(cfg["lighting"]["presets"]), 0)     # preserved from DEFAULT_CONFIG
            self.assertEqual(cfg["per_app_bindings"], {})

    def test_validate_config_catches_all_schema_errors(self):
        bad_cfg = {
            "device": {"product_id": False, "transaction_id": "not-an-int"},
            "bindings": {
                "bogus_btn": {"type": "switch_app"},
                "xbutton1": {"type": "hotkey", "keys": "ctrl+bogus"},
                "xbutton2": {"type": "media", "command": "explode"},
            },
            "lighting": {"presets": [{"effect": "invalid_fx", "color": "-10000"}]},
        }
        errs = razer_lite.validate_config(bad_cfg)
        self.assertGreaterEqual(len(errs), 5)

    def test_default_config_validates_cleanly(self):
        cfg_path = Path(__file__).resolve().parent.parent / "config.json"
        cfg = razer_lite.load_config(cfg_path)
        self.assertEqual(razer_lite.validate_config(cfg), [])
        self.assertEqual(razer_lite.main(["--config", str(cfg_path), "check-config"]), 0)


class TestSettingsUiLogic(unittest.TestCase):
    def test_action_ui_round_trips(self):
        from win_ui import action_dict_to_ui_state, summarize_action, ui_state_to_action_dict

        samples = [
            {"type": "passthrough"},
            {"type": "switch_app"},
            {"type": "cycle_apps", "direction": "next"},
            {"type": "cycle_apps", "direction": "prev"},
            {"type": "task_view"},
            {"type": "desktop_prev"},
            {"type": "desktop_next"},
            {"type": "lighting_next"},
            {"type": "hotkey", "keys": "ctrl+shift+t", "hold": True},
            {"type": "focus_app", "exe": "Code.exe", "launch": "code"},
            {"type": "media", "command": "vol_up"},
            {"type": "mouse", "command": "double_click"},
        ]
        for action in samples:
            ui_state = action_dict_to_ui_state(action)
            rebuilt = ui_state_to_action_dict(ui_state)
            self.assertEqual(rebuilt, action)
            self.assertTrue(len(summarize_action(action)) > 0)

    def test_ui_rejects_invalid_hotkey_and_empty_focus_exe(self):
        from win_ui import ui_state_to_action_dict

        with self.assertRaises(ValueError):
            ui_state_to_action_dict({"ui_type": "hotkey", "keys": "ctrl+notakey"})
        with self.assertRaises(ValueError):
            ui_state_to_action_dict({"ui_type": "focus_app", "exe": "   "})

    def test_daemon_reload_config_updates_snapshot_safely(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            cfg = razer_lite.load_config(cfg_path)
            daemon = razer_lite.DaemonApp(cfg_path, cfg)
            self.assertEqual(daemon.get_config_snapshot()["bindings"]["xbutton1"]["type"], "switch_app")

            # Simulate Settings UI saving a new binding
            updated = razer_lite.load_config(cfg_path)
            updated["bindings"]["xbutton1"] = {"type": "task_view"}
            razer_lite.save_config_atomic(cfg_path, updated)
            daemon.reload_config()
            self.assertEqual(daemon.get_config_snapshot()["bindings"]["xbutton1"]["type"], "task_view")


if __name__ == "__main__":
    unittest.main()
