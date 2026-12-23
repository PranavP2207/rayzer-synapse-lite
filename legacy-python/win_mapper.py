"""Zero-dependency Windows mouse & F13-F24 button remapper with smart app switching.

Uses Win32 WH_MOUSE_LL / WH_KEYBOARD_LL hooks, SendInput (with hardware scan codes),
DWM cloaked-window checks, and foreground process detection via ctypes only.
Actions execute on a dedicated worker thread so low-level hook callbacks return
in microseconds and never trip Windows' LowLevelHooksTimeout.
"""

from __future__ import annotations

import ctypes
import logging
import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("razer_lite")

# --- Virtual-Key Table (platform-independent so config validation works anywhere) ---

VK_MAP: Dict[str, int] = {
    # Modifiers
    "ctrl": 0x11,
    "control": 0x11,
    "lctrl": 0xA2,
    "rctrl": 0xA3,
    "alt": 0x12,
    "lalt": 0xA4,
    "ralt": 0xA5,
    "shift": 0x10,
    "lshift": 0xA0,
    "rshift": 0xA1,
    "win": 0x5B,
    "lwin": 0x5B,
    "rwin": 0x5C,
    # Navigation & editing
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "printscreen": 0x2C,
    "prtsc": 0x2C,
    "capslock": 0x14,
    "numlock": 0x90,
    "scrolllock": 0x91,
    "apps": 0x5D,
    "menu": 0x5D,
    # Media & volume
    "vol_mute": 0xAD,
    "mute": 0xAD,
    "vol_down": 0xAE,
    "vol_up": 0xAF,
    "media_next": 0xB0,
    "next": 0xB0,
    "media_prev": 0xB1,
    "prev": 0xB1,
    "media_stop": 0xB2,
    "stop": 0xB2,
    "media_play_pause": 0xB3,
    "play_pause": 0xB3,
    # Browser keys
    "browser_back": 0xA6,
    "browser_forward": 0xA7,
    "browser_refresh": 0xA8,
    # OEM punctuation
    "minus": 0xBD,
    "equal": 0xBB,
    "plus": 0xBB,
    "lbracket": 0xDB,
    "rbracket": 0xDD,
    "backslash": 0xDC,
    "semicolon": 0xBA,
    "quote": 0xDE,
    "comma": 0xBC,
    "period": 0xBE,
    "slash": 0xBF,
    "grave": 0xC0,
    # Numpad operators
    "num_multiply": 0x6A,
    "num_add": 0x6B,
    "num_subtract": 0x6D,
    "num_decimal": 0x6E,
    "num_divide": 0x6F,
}

for _c in "0123456789":
    VK_MAP[_c] = ord(_c)
    VK_MAP[f"num{_c}"] = 0x60 + int(_c)
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[_c] = ord(_c.upper())
for _n in range(1, 25):
    VK_MAP[f"f{_n}"] = 0x6F + _n

MEDIA_ACTION_VK: Dict[str, int] = {
    k: VK_MAP[k] for k in ("play_pause", "next", "prev", "stop", "vol_up", "vol_down", "mute")
}

EXTENDED_VKS = frozenset({
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
    0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0xA3, 0xA5,
    0xA6, 0xA7, 0xA8, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3,
})

SUPPORTED_MOUSE_BUTTONS = frozenset({
    "xbutton1",      # Mouse 4 (Back side button)
    "xbutton2",      # Mouse 5 (Forward side button)
    "middle",        # Scroll wheel click
    "hwheel_left",   # Tilt wheel left
    "hwheel_right",  # Tilt wheel right
})

SUPPORTED_EXTRA_KEYS = frozenset(f"f{n}" for n in range(13, 25))
SUPPORTED_TRIGGERS = SUPPORTED_MOUSE_BUTTONS | SUPPORTED_EXTRA_KEYS

SUPPORTED_ACTION_TYPES = frozenset({
    "passthrough",
    "none",
    "switch_app",
    "cycle_apps",
    "task_view",
    "desktop_prev",
    "desktop_next",
    "focus_app",
    "hotkey",
    "media",
    "mouse",
    "lighting_next",
})

SUPPORTED_MOUSE_COMMANDS = frozenset({"double_click", "middle_click", "back", "forward"})


def parse_hotkey_combo(combo: str) -> List[int]:
    """Parse a hotkey string like 'ctrl+shift+t' or 'alt+tab' into VK codes."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError(f"Empty hotkey combo: {combo!r}")
    vks = []
    for p in parts:
        if p not in VK_MAP:
            raise ValueError(f"Unknown key name {p!r} in combo {combo!r}")
        vks.append(VK_MAP[p])
    return vks


def _lookup_case_insensitive(mapping: Any, key_lower: str) -> Tuple[bool, Any]:
    if not isinstance(mapping, dict):
        return False, None
    if key_lower in mapping:
        return True, mapping[key_lower]
    for k, v in mapping.items():
        if isinstance(k, str) and k.lower() == key_lower:
            return True, v
    return False, None


def _is_passthrough(action: Any) -> bool:
    if not action or not isinstance(action, dict):
        return True
    return str(action.get("type", "passthrough")).strip().lower() in ("passthrough", "none", "")


def resolve_binding_for_app(
    config: dict,
    trigger: str,
    foreground_exe: Optional[str],
) -> Optional[dict]:
    """Resolve the active action dict for a button/key trigger given the active app."""
    trigger_key = trigger.strip().lower()
    per_app = config.get("per_app_bindings")
    if foreground_exe and isinstance(per_app, dict):
        found_app, app_map = _lookup_case_insensitive(per_app, foreground_exe.lower())
        if found_app and isinstance(app_map, dict):
            found_trigger, action = _lookup_case_insensitive(app_map, trigger_key)
            if found_trigger:
                return None if _is_passthrough(action) else action

    default_map = config.get("bindings")
    found_default, action = _lookup_case_insensitive(default_map, trigger_key)
    if found_default:
        return None if _is_passthrough(action) else action
    return None


# --- Win32 Implementation ---

if sys.platform == "win32":
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    except OSError:
        dwmapi = None

    LRESULT = ctypes.c_ssize_t
    WPARAM = ctypes.c_size_t
    LPARAM = ctypes.c_ssize_t
    ULONG_PTR = ctypes.c_size_t

    WH_MOUSE_LL = 14
    WH_KEYBOARD_LL = 13

    WM_MBUTTONDOWN = 0x0207
    WM_MBUTTONUP = 0x0208
    WM_XBUTTONDOWN = 0x020B
    WM_XBUTTONUP = 0x020C
    WM_MOUSEHWHEEL = 0x020E
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    WM_SYSKEYDOWN = 0x0104
    WM_SYSKEYUP = 0x0105
    WM_QUIT = 0x0012
    PM_NOREMOVE = 0x0000

    XBUTTON1 = 0x0001
    XBUTTON2 = 0x0002

    LLMHF_INJECTED = 0x00000001
    LLKHF_INJECTED = 0x00000010

    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    MAPVK_VK_TO_VSC = 0

    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040
    MOUSEEVENTF_XDOWN = 0x0080
    MOUSEEVENTF_XUP = 0x0100

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_APPWINDOW = 0x00040000
    GW_OWNER = 4
    SW_RESTORE = 9
    DWMWA_CLOAKED = 14

    class MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("pt", wintypes.POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [
            ("type", wintypes.DWORD),
            ("u", _INPUT_UNION),
        ]

    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, LPARAM)

    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = wintypes.HHOOK

    user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    user32.UnhookWindowsHookEx.restype = wintypes.BOOL

    user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, WPARAM, LPARAM]
    user32.CallNextHookEx.restype = LRESULT

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT

    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    user32.EnumWindows.argtypes = [WNDENUMPROC, LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL

    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND

    user32.GetWindowLongPtrW = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t

    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int

    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL

    user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.restype = wintypes.BOOL

    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = wintypes.BOOL

    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL

    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT

    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, WPARAM, LPARAM]
    user32.PostThreadMessageW.restype = wintypes.BOOL

    if dwmapi is not None:
        dwmapi.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
        ]
        dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


def get_exe_name_for_hwnd(hwnd: int) -> Optional[str]:
    """Return lowercase executable basename (e.g. 'chrome.exe') for a window handle."""
    if sys.platform != "win32" or not hwnd:
        return None
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return None
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(hproc)
    return None


def _is_window_cloaked(hwnd: int) -> bool:
    """Return True if DWM reports the window is cloaked (hidden UWP frame or other virtual desktop)."""
    if sys.platform != "win32" or dwmapi is None:
        return False
    cloaked = wintypes.DWORD(0)
    hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    return hr == 0 and cloaked.value != 0


def _make_key_input(vk: int, *, keyup: bool = False):
    flags = (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0) | (KEYEVENTF_KEYUP if keyup else 0)
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFFFF
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def send_keys_down(vks: List[int]) -> None:
    if sys.platform != "win32" or not vks:
        return
    events = [_make_key_input(vk, keyup=False) for vk in vks]
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def send_keys_up(vks: List[int]) -> None:
    if sys.platform != "win32" or not vks:
        return
    events = [_make_key_input(vk, keyup=True) for vk in reversed(vks)]
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def send_key_combo(vks: List[int]) -> None:
    """Press all virtual keys in order, then release in reverse order via SendInput."""
    if sys.platform != "win32" or not vks:
        return
    events = [_make_key_input(vk, keyup=False) for vk in vks] + [
        _make_key_input(vk, keyup=True) for vk in reversed(vks)
    ]
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def send_mouse_action(command: str) -> None:
    """Synthesize common mouse actions (double_click, middle_click, back, forward)."""
    if sys.platform != "win32":
        return
    cmd = command.strip().lower()
    seq: List[Tuple[int, int]] = []
    if cmd == "double_click":
        seq = [(MOUSEEVENTF_LEFTDOWN, 0), (MOUSEEVENTF_LEFTUP, 0), (MOUSEEVENTF_LEFTDOWN, 0), (MOUSEEVENTF_LEFTUP, 0)]
    elif cmd == "middle_click":
        seq = [(MOUSEEVENTF_MIDDLEDOWN, 0), (MOUSEEVENTF_MIDDLEUP, 0)]
    elif cmd == "back":
        seq = [(MOUSEEVENTF_XDOWN, XBUTTON1), (MOUSEEVENTF_XUP, XBUTTON1)]
    elif cmd == "forward":
        seq = [(MOUSEEVENTF_XDOWN, XBUTTON2), (MOUSEEVENTF_XUP, XBUTTON2)]
    if not seq:
        return
    events = []
    for flags, data in seq:
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(dx=0, dy=0, mouseData=data, dwFlags=flags, time=0, dwExtraInfo=0)
        events.append(inp)
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def _get_foreground_hwnd() -> int:
    if sys.platform != "win32":
        return 0
    return int(user32.GetForegroundWindow() or 0)


def _activate_window(hwnd: int) -> bool:
    """Reliably bring a desktop window to the foreground on Windows."""
    if sys.platform != "win32" or not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    fg = _get_foreground_hwnd()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != cur_tid:
        attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
    try:
        return bool(user32.SetForegroundWindow(hwnd))
    finally:
        if attached:
            user32.AttachThreadInput(fg_tid, cur_tid, False)


def list_switchable_windows() -> List[Tuple[int, str]]:
    """Return visible, non-cloaked top-level app windows (including UWP) as [(hwnd, exe), ...]."""
    if sys.platform != "win32":
        return []
    wins: List[Tuple[int, str]] = []

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.GetWindowTextLengthW(hwnd) <= 0:
            return True
        if _is_window_cloaked(hwnd):
            return True
        ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if (ex_style & WS_EX_TOOLWINDOW) and not (ex_style & WS_EX_APPWINDOW):
            return True
        if user32.GetWindow(hwnd, GW_OWNER) and not (ex_style & WS_EX_APPWINDOW):
            return True
        exe = get_exe_name_for_hwnd(hwnd) or ""
        if exe in ("shellexperiencehost.exe", "textinputhost.exe", "searchhost.exe", "startmenuexperiencehost.exe"):
            return True
        wins.append((int(hwnd), exe))
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return wins


class ActionDispatcher:
    """Executes remapped mouse actions on a background worker thread."""

    CYCLE_SESSION_TIMEOUT_S = 3.5

    def __init__(
        self,
        on_lighting_next: Optional[Callable[[], None]] = None,
        *,
        window_lister: Callable[[], List[Tuple[int, str]]] = list_switchable_windows,
        foreground_getter: Callable[[], int] = _get_foreground_hwnd,
        window_activator: Callable[[int], bool] = _activate_window,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.on_lighting_next = on_lighting_next
        self._list_windows = window_lister
        self._get_fg = foreground_getter
        self._activate = window_activator
        self._clock = clock
        self._cycle_snapshot: List[int] = []
        self._cycle_cursor: int = 0
        self._cycle_last_ts: float = 0.0

    def _activate_next_in(self, hwnds: List[int], direction: int = 1) -> Optional[int]:
        if not hwnds:
            return None
        fg = self._get_fg()
        if fg in hwnds:
            target = hwnds[(hwnds.index(fg) + direction) % len(hwnds)]
        else:
            target = hwnds[0]
        self._activate(target)
        return target

    def _cycle_all_windows(self, direction: int) -> Optional[int]:
        """Walk through every open window without oscillating between Z-order indices 0 & 1."""
        now = self._clock()
        live = [h for h, _ in self._list_windows()]
        if not live:
            self._cycle_snapshot = []
            return None

        # Start a fresh snapshot if idle past timeout or snapshot no longer matches live set
        if (
            not self._cycle_snapshot
            or (now - self._cycle_last_ts) > self.CYCLE_SESSION_TIMEOUT_S
            or set(self._cycle_snapshot) != set(live)
        ):
            self._cycle_snapshot = live
            fg = self._get_fg()
            self._cycle_cursor = live.index(fg) if fg in live else 0

        self._cycle_cursor = (self._cycle_cursor + direction) % len(self._cycle_snapshot)
        self._cycle_last_ts = now
        target = self._cycle_snapshot[self._cycle_cursor]
        self._activate(target)
        return target

    def execute(self, action: dict, *, phase: str = "down") -> None:
        kind = str(action.get("type", "")).strip().lower()

        # Hold-mode hotkey: press on button down, release on button up
        if kind == "hotkey" and action.get("hold"):
            combo = str(action.get("keys", ""))
            if not combo:
                return
            vks = parse_hotkey_combo(combo)
            if phase == "down":
                send_keys_down(vks)
            elif phase == "up":
                send_keys_up(vks)
            return

        if phase != "down":
            return

        if kind == "switch_app":
            # Switch directly to the previous window via Win32 activation (reliable even when Alt+Tab is blocked),
            # falling back to Alt+Tab only if fewer than 2 windows are listed.
            wins = [h for h, _ in self._list_windows()]
            fg = self._get_fg()
            others = [h for h in wins if h != fg]
            if others:
                self._activate(others[0])
            else:
                send_key_combo([VK_MAP["alt"], VK_MAP["tab"]])
        elif kind == "task_view":
            send_key_combo([VK_MAP["win"], VK_MAP["tab"]])
        elif kind == "desktop_prev":
            send_key_combo([VK_MAP["win"], VK_MAP["ctrl"], VK_MAP["left"]])
        elif kind == "desktop_next":
            send_key_combo([VK_MAP["win"], VK_MAP["ctrl"], VK_MAP["right"]])
        elif kind == "cycle_apps":
            direction = -1 if str(action.get("direction", "next")).lower() in ("prev", "previous", "back") else 1
            self._cycle_all_windows(direction)
        elif kind == "focus_app":
            target_exe = str(action.get("exe", "")).lower().strip()
            launch_cmd = action.get("launch")
            if not target_exe:
                return
            matches = [h for h, exe in self._list_windows() if exe == target_exe]
            if matches:
                self._activate_next_in(matches, direction=1)
            elif launch_cmd:
                try:
                    cmd_list = launch_cmd if isinstance(launch_cmd, list) else shlex.split(str(launch_cmd), posix=False)
                    if cmd_list:
                        subprocess.Popen(cmd_list, shell=False)
                except OSError as exc:
                    log.warning("Failed to launch %r: %s", launch_cmd, exc)
        elif kind == "hotkey":
            combo = str(action.get("keys", ""))
            if combo:
                send_key_combo(parse_hotkey_combo(combo))
        elif kind == "media":
            cmd = str(action.get("command", "play_pause")).lower()
            vk = MEDIA_ACTION_VK.get(cmd)
            if vk is not None:
                send_key_combo([vk])
        elif kind == "mouse":
            send_mouse_action(str(action.get("command", "")))
        elif kind == "lighting_next":
            if self.on_lighting_next:
                self.on_lighting_next()


class MouseRemapper:
    """Background Win32 Low-Level Mouse (+ F13-F24 Keyboard) Hook manager."""

    HWHEEL_DEBOUNCE_S = 0.18

    def __init__(
        self,
        get_config: Callable[[], dict],
        dispatcher: ActionDispatcher,
    ):
        self._get_config = get_config
        self._dispatcher = dispatcher
        self.enabled = True
        self._queue: "queue.Queue[Optional[Tuple[dict, str]]]" = queue.Queue()
        self._stop_event = threading.Event()
        self._hook_ready = threading.Event()
        self._hook_thread: Optional[threading.Thread] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._hook_tid: Optional[int] = None
        self._suppressed_actions: Dict[str, dict] = {}
        self._last_hwheel_time = 0.0
        self._mouse_proc_ref = None
        self._kbd_proc_ref = None

    def start(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("MouseRemapper requires Windows.")
        self._stop_event.clear()
        self._hook_ready.clear()
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name="action-worker")
        self._worker_thread.start()
        self._hook_thread = threading.Thread(target=self._hook_loop, daemon=True, name="win32-hooks")
        self._hook_thread.start()
        self._hook_ready.wait(timeout=2.0)

    def stop(self) -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        tid = self._hook_tid
        self._hook_tid = None
        if sys.platform == "win32" and tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        self._queue.put(None)
        if self._hook_thread:
            self._hook_thread.join(timeout=2.0)
        if self._worker_thread:
            self._worker_thread.join(timeout=2.0)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            item = self._queue.get()
            if item is None:
                break
            action, phase = item
            try:
                self._dispatcher.execute(action, phase=phase)
            except Exception as exc:
                log.exception("Action execution failed: %s", exc)

    def _resolve_active_action(self, trigger: str) -> Optional[dict]:
        if not self.enabled:
            return None
        cfg = self._get_config()
        fg = _get_foreground_hwnd()
        exe = get_exe_name_for_hwnd(fg) if fg else None
        return resolve_binding_for_app(cfg, trigger, exe)

    def _handle_trigger(self, trigger: str, is_down: bool, is_up: bool) -> bool:
        """Shared down/up suppression logic for mouse buttons and F13-F24 keys."""
        if is_up:
            prev_action = self._suppressed_actions.pop(trigger, None)
            if prev_action is not None:
                if prev_action.get("hold"):
                    self._queue.put((prev_action, "up"))
                return True
            return False

        if is_down and self.enabled:
            # Ignore OS keyboard auto-repeat if trigger is already held
            if trigger in self._suppressed_actions:
                return True
            action = self._resolve_active_action(trigger)
            if action is not None:
                self._suppressed_actions[trigger] = action
                self._queue.put((action, "down"))
                return True
        return False

    def _hook_loop(self) -> None:
        self._hook_tid = int(kernel32.GetCurrentThreadId())
        # Force creation of this thread's Win32 message queue before signaling ready
        dummy = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(dummy), None, 0, 0, PM_NOREMOVE)

        def _mouse_proc(nCode: int, wParam: int, lParam: int) -> int:
            try:
                if nCode >= 0:
                    info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    if not (info.flags & LLMHF_INJECTED):
                        if wParam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                            xbtn = (info.mouseData >> 16) & 0xFFFF
                            trigger = "xbutton1" if xbtn == XBUTTON1 else ("xbutton2" if xbtn == XBUTTON2 else None)
                            if trigger and self._handle_trigger(trigger, wParam == WM_XBUTTONDOWN, wParam == WM_XBUTTONUP):
                                return 1
                        elif wParam in (WM_MBUTTONDOWN, WM_MBUTTONUP):
                            if self._handle_trigger("middle", wParam == WM_MBUTTONDOWN, wParam == WM_MBUTTONUP):
                                return 1
                        elif wParam == WM_MOUSEHWHEEL and self.enabled:
                            delta = ctypes.c_short((info.mouseData >> 16) & 0xFFFF).value
                            if delta != 0:
                                trigger = "hwheel_right" if delta > 0 else "hwheel_left"
                                action = self._resolve_active_action(trigger)
                                if action is not None:
                                    # Always suppress horizontal scroll when bound; debounce action enqueue only
                                    now = time.monotonic()
                                    if now - self._last_hwheel_time > self.HWHEEL_DEBOUNCE_S:
                                        self._last_hwheel_time = now
                                        self._queue.put((action, "down"))
                                    return 1
            except Exception as exc:
                log.exception("Exception in mouse hook: %s", exc)
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        def _kbd_proc(nCode: int, wParam: int, lParam: int) -> int:
            try:
                if nCode >= 0:
                    info = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not (info.flags & LLKHF_INJECTED):
                        vk = int(info.vkCode)
                        if 0x7C <= vk <= 0x87:  # F13..F24 only
                            trigger = f"f{vk - 0x6F}"
                            if self._handle_trigger(
                                trigger,
                                wParam in (WM_KEYDOWN, WM_SYSKEYDOWN),
                                wParam in (WM_KEYUP, WM_SYSKEYUP),
                            ):
                                return 1
            except Exception as exc:
                log.exception("Exception in keyboard hook: %s", exc)
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._mouse_proc_ref = HOOKPROC(_mouse_proc)
        self._kbd_proc_ref = HOOKPROC(_kbd_proc)

        h_mouse = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc_ref, None, 0)
        h_kbd = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kbd_proc_ref, None, 0)
        if not h_mouse:
            log.error("SetWindowsHookExW(WH_MOUSE_LL) failed (err=%d)", ctypes.get_last_error())
        if not h_kbd:
            log.error("SetWindowsHookExW(WH_KEYBOARD_LL) failed (err=%d)", ctypes.get_last_error())

        self._hook_ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if h_mouse:
                user32.UnhookWindowsHookEx(h_mouse)
            if h_kbd:
                user32.UnhookWindowsHookEx(h_kbd)
