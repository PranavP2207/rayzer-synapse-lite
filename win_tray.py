"""Zero-dependency Windows System Tray icon & context menu (Shell_NotifyIconW).

Fixes standard Win32 pitfalls:
- Uses exact Win32 V1 NOTIFYICONDATAW layout (szTip[64], valid cbSize on x86/x64)
- Re-registers tray icon automatically on Explorer restart (TaskbarCreated)
- Posts WM_NULL after TrackPopupMenu per Microsoft KB135788
- Guards all WNDPROC callbacks against uncaught Python exceptions
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from typing import List, Protocol

log = logging.getLogger("razer_lite")


class TrayDelegate(Protocol):
    config_path: str

    def get_presets(self) -> List[dict]: ...
    def get_active_preset_idx(self) -> int: ...
    def select_preset(self, idx: int) -> None: ...
    def set_brightness(self, pct: int) -> None: ...
    def is_remapping_enabled(self) -> bool: ...
    def toggle_remapping(self) -> None: ...
    def open_settings_ui(self) -> None: ...
    def reload_config(self) -> None: ...
    def shutdown(self) -> None: ...


# Exact Win32 V1 NOTIFYICONDATAW struct (works on every Windows version, x86 & x64).
# Defined unconditionally so unit tests can assert struct layout on any platform.
class NOTIFYICONDATAW_V1(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("hWnd", ctypes.c_void_p),
        ("uID", ctypes.c_uint32),
        ("uFlags", ctypes.c_uint32),
        ("uCallbackMessage", ctypes.c_uint32),
        ("hIcon", ctypes.c_void_p),
        ("szTip", ctypes.c_wchar * 64),
    ]


if sys.platform == "win32":
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    LRESULT = ctypes.c_ssize_t
    WPARAM = ctypes.c_size_t
    LPARAM = ctypes.c_ssize_t

    WM_NULL = 0x0000
    WM_DESTROY = 0x0002
    WM_USER = 0x0400
    WM_TRAYICON = WM_USER + 20
    WM_RBUTTONUP = 0x0205
    WM_LBUTTONDBLCLK = 0x0203

    NIM_ADD = 0x00000000
    NIM_DELETE = 0x00000002

    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004

    MF_STRING = 0x00000000
    MF_CHECKED = 0x00000008
    MF_POPUP = 0x00000010
    MF_SEPARATOR = 0x00000800
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100

    IDI_APPLICATION = 32512

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HCURSOR),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    user32.DefWindowProcW.restype = LRESULT

    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT

    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = wintypes.ATOM

    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.UnregisterClassW.restype = wintypes.BOOL

    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND

    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL

    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadIconW.restype = wintypes.HICON

    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wintypes.HMENU

    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.AppendMenuW.restype = wintypes.BOOL

    user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, wintypes.HWND, ctypes.c_void_p,
    ]
    user32.TrackPopupMenu.restype = wintypes.BOOL

    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.DestroyMenu.restype = wintypes.BOOL

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL

    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL

    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None

    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = wintypes.BOOL

    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL

    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT

    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW_V1)]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL

    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE


ID_OPEN_UI = 1000
ID_TOGGLE_REMAP = 1001
ID_RELOAD_CONFIG = 1002
ID_OPEN_CONFIG = 1003
ID_EXIT = 1099
ID_PRESET_BASE = 2000
ID_BRIGHTNESS_BASE = 3000
BRIGHTNESS_STEPS = (100, 75, 50, 25, 0)


class TrayApp:
    """Runs the Win32 message loop for the system tray icon."""

    def __init__(self, delegate: TrayDelegate):
        self._delegate = delegate
        self._wndproc_ref = None
        self._nid = None

    def _open_config(self) -> None:
        try:
            os.startfile(self._delegate.config_path)
        except OSError as exc:
            log.warning("Could not open config file %s: %s", self._delegate.config_path, exc)

    def _add_tray_icon(self) -> bool:
        if self._nid is None:
            return False
        ok = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)))
        if not ok:
            log.error("Shell_NotifyIconW(NIM_ADD) failed (err=%d)", ctypes.get_last_error())
        return ok

    def run(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("TrayApp requires Windows.")

        hinst = kernel32.GetModuleHandleW(None)
        class_name = "RayzerSynapseLiteTrayClass"
        wm_taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

        def _wnd_proc(hwnd, msg, wparam, lparam):
            try:
                if wm_taskbar_created and msg == wm_taskbar_created:
                    self._add_tray_icon()
                    return 0
                if msg == WM_TRAYICON:
                    if lparam == WM_RBUTTONUP:
                        self._show_menu(hwnd)
                        return 0
                    if lparam == WM_LBUTTONDBLCLK:
                        self._delegate.open_settings_ui()
                        return 0
                elif msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
            except Exception as exc:
                log.exception("Unhandled error in tray WNDPROC: %s", exc)
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(_wnd_proc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        wc.hIcon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
        if not user32.RegisterClassW(ctypes.byref(wc)):
            raise OSError(f"RegisterClassW failed (err={ctypes.get_last_error()})")

        hwnd = user32.CreateWindowExW(
            0, class_name, "Rayzer Synapse Lite", 0, 0, 0, 0, 0, None, None, hinst, None
        )
        if not hwnd:
            user32.UnregisterClassW(class_name, hinst)
            raise OSError(f"CreateWindowExW failed (err={ctypes.get_last_error()})")

        nid = NOTIFYICONDATAW_V1()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW_V1)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = wc.hIcon
        nid.szTip = "Rayzer Synapse Lite (Double-click for Settings)"
        self._nid = nid
        self._add_tray_icon()

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, hinst)

    def _show_menu(self, hwnd) -> None:
        menu = user32.CreatePopupMenu()
        light_sub = user32.CreatePopupMenu()
        bright_sub = user32.CreatePopupMenu()
        if not menu or not light_sub or not bright_sub:
            for h in (menu, light_sub, bright_sub):
                if h:
                    user32.DestroyMenu(h)
            return

        presets = self._delegate.get_presets()
        active_idx = self._delegate.get_active_preset_idx()
        for idx, p in enumerate(presets):
            label = p.get("name") or f"Preset {idx + 1} ({p.get('effect', 'static')})"
            flags = MF_STRING | (MF_CHECKED if idx == active_idx else 0)
            user32.AppendMenuW(light_sub, flags, ID_PRESET_BASE + idx, label)

        for idx, pct in enumerate(BRIGHTNESS_STEPS):
            label = "Off (0%)" if pct == 0 else f"{pct}%"
            user32.AppendMenuW(bright_sub, MF_STRING, ID_BRIGHTNESS_BASE + idx, label)

        remap_flags = MF_STRING | (MF_CHECKED if self._delegate.is_remapping_enabled() else 0)
        user32.AppendMenuW(menu, MF_STRING, ID_OPEN_UI, "Open Settings UI...")
        user32.AppendMenuW(menu, remap_flags, ID_TOGGLE_REMAP, "Button Remapping Enabled")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_POPUP, light_sub, "Mouse Lighting Pattern")
        user32.AppendMenuW(menu, MF_POPUP, bright_sub, "Mouse Brightness")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_OPEN_CONFIG, "Edit config.json...")
        user32.AppendMenuW(menu, MF_STRING, ID_RELOAD_CONFIG, "Reload Config")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_EXIT, "Quit")

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(
            menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, None
        )
        user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)

        if cmd == ID_OPEN_UI:
            self._delegate.open_settings_ui()
        elif cmd == ID_TOGGLE_REMAP:
            self._delegate.toggle_remapping()
        elif cmd == ID_OPEN_CONFIG:
            self._open_config()
        elif cmd == ID_RELOAD_CONFIG:
            self._delegate.reload_config()
        elif cmd == ID_EXIT:
            self._delegate.shutdown()
            user32.PostQuitMessage(0)
        elif ID_PRESET_BASE <= cmd < ID_PRESET_BASE + len(presets):
            self._delegate.select_preset(cmd - ID_PRESET_BASE)
        elif ID_BRIGHTNESS_BASE <= cmd < ID_BRIGHTNESS_BASE + len(BRIGHTNESS_STEPS):
            self._delegate.set_brightness(BRIGHTNESS_STEPS[cmd - ID_BRIGHTNESS_BASE])
