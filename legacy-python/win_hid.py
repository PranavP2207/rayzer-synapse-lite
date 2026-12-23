"""Zero-dependency Windows USB HID transport & thread-safe Razer lighting controller.

Uses Win32 setupapi.dll, hid.dll, and kernel32.dll via ctypes only (no pip installs,
no Razer drivers or Synapse services required).
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple, Union

from razer_protocol import (
    DEFAULT_TRANSACTION_IDS,
    FALLBACK_LED_ZONES,
    LED_ZONE_MAP,
    RAZER_VID,
    SUPPORTED_REPORT_SIZES,
    DeviceMode,
    LedId,
    LightingPreset,
    ParsedResponse,
    ProtocolStatus,
    StorageMode,
    cmd_chroma_brightness,
    cmd_chroma_effect,
    cmd_classic_brightness,
    cmd_classic_effect,
    cmd_classic_led_mode,
    cmd_classic_led_rgb,
    cmd_classic_led_state,
    cmd_get_device_mode,
    cmd_get_firmware_version,
    cmd_set_device_mode,
    parse_response,
)

# Keywords indicating non-mouse Razer peripherals so mice are prioritized when product_id is unset.
NON_MOUSE_HINTS = ("keyboard", "blackwidow", "huntsman", "ornata", "cynosa", "headset", "kraken", "blackshark", "barracuda", "firefly", "goliathus", "seiren", "kiyo", "nommo", "leviathan", "chroma addressable")
MOUSE_HINTS = ("mouse", "deathadder", "viper", "basilisk", "naga", "cobra", "orochi", "mamba", "lancehead", "atheris", "taipan", "abyssus", "pro click")

RETRYABLE_STATUSES = (ProtocolStatus.NEW_COMMAND, ProtocolStatus.BUSY, ProtocolStatus.TIMEOUT)


@dataclass
class RazerHidDeviceInfo:
    path: str
    vendor_id: int
    product_id: int
    version_number: int
    product_name: str
    feature_report_len: int
    usage_page: int
    usage: int
    transaction_id: int = 0x1F
    firmware_version: str = ""
    probed: bool = False

    @property
    def looks_like_mouse(self) -> bool:
        lower = self.product_name.lower()
        if any(k in lower for k in MOUSE_HINTS):
            return True
        if any(k in lower for k in NON_MOUSE_HINTS):
            return False
        # HID Generic Desktop Mouse is usage_page=0x01, usage=0x02
        return self.usage_page == 0x01 and self.usage == 0x02


if sys.platform == "win32":
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    hid = ctypes.WinDLL("hid", use_last_error=True)

    DIGCF_PRESENT = 0x00000002
    DIGCF_DEVICEINTERFACE = 0x00000010
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    HDEVINFO = ctypes.c_void_p

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("InterfaceClassGuid", GUID),
            ("Flags", wintypes.DWORD),
            ("Reserved", ctypes.c_size_t),
        ]

    class HIDD_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("Size", wintypes.ULONG),
            ("VendorID", wintypes.USHORT),
            ("ProductID", wintypes.USHORT),
            ("VersionNumber", wintypes.USHORT),
        ]

    class HIDP_CAPS(ctypes.Structure):
        _fields_ = [
            ("Usage", wintypes.USHORT),
            ("UsagePage", wintypes.USHORT),
            ("InputReportByteLength", wintypes.USHORT),
            ("OutputReportByteLength", wintypes.USHORT),
            ("FeatureReportByteLength", wintypes.USHORT),
            ("Reserved", wintypes.USHORT * 17),
            ("NumberLinkCollectionNodes", wintypes.USHORT),
            ("NumberInputButtonCaps", wintypes.USHORT),
            ("NumberInputValueCaps", wintypes.USHORT),
            ("NumberInputDataIndices", wintypes.USHORT),
            ("NumberOutputButtonCaps", wintypes.USHORT),
            ("NumberOutputValueCaps", wintypes.USHORT),
            ("NumberOutputDataIndices", wintypes.USHORT),
            ("NumberFeatureButtonCaps", wintypes.USHORT),
            ("NumberFeatureValueCaps", wintypes.USHORT),
            ("NumberFeatureDataIndices", wintypes.USHORT),
        ]

    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
    hid.HidD_GetHidGuid.restype = None

    hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
    hid.HidD_GetAttributes.restype = wintypes.BOOLEAN

    hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetProductString.restype = wintypes.BOOLEAN

    hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidD_GetPreparsedData.restype = wintypes.BOOLEAN

    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidD_FreePreparsedData.restype = wintypes.BOOLEAN

    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
    hid.HidP_GetCaps.restype = wintypes.LONG

    hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_SetFeature.restype = wintypes.BOOLEAN

    hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetFeature.restype = wintypes.BOOLEAN

    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD,
    ]
    setupapi.SetupDiGetClassDevsW.restype = HDEVINFO

    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        HDEVINFO, ctypes.c_void_p, ctypes.POINTER(GUID), wintypes.DWORD,
        ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL

    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        HDEVINFO, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL

    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [HDEVINFO]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


def _open_hid_handle(path: str):
    if sys.platform != "win32":
        raise RuntimeError("Win32 HID transport requires Windows.")
    # Try DesiredAccess=0 first (avoids UAC on standard mouse/keyboard TLCs), then R/W fallback.
    for access in (0, GENERIC_READ | GENERIC_WRITE):
        handle = kernel32.CreateFileW(
            path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
        )
        if handle and handle != INVALID_HANDLE_VALUE:
            return handle
    return None


def enumerate_razer_hid_devices(
    product_id_filter: Optional[int] = None,
) -> List[RazerHidDeviceInfo]:
    """Find connected Razer USB HID interfaces supporting 91-byte or 65-byte Feature Reports."""
    if sys.platform != "win32":
        return []

    hid_guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))
    dev_info = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if not dev_info or dev_info == INVALID_HANDLE_VALUE:
        return []

    results: List[RazerHidDeviceInfo] = []
    seen_paths = set()
    cb_size = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                dev_info, None, ctypes.byref(hid_guid), idx, ctypes.byref(iface)
            ):
                break
            idx += 1

            req_size = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(iface), None, 0, ctypes.byref(req_size), None
            )
            if req_size.value < cb_size:
                continue

            buf = ctypes.create_string_buffer(req_size.value)
            ctypes.memmove(buf, ctypes.byref(wintypes.DWORD(cb_size)), 4)

            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(iface), buf, req_size.value, None, None
            ):
                continue

            raw_path = buf.raw[4:]
            path = raw_path.decode("utf-16le", errors="ignore").split("\x00", 1)[0]
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)

            handle = _open_hid_handle(path)
            if not handle:
                continue
            try:
                attrs = HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
                if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
                    continue
                if attrs.VendorID != RAZER_VID:
                    continue
                if product_id_filter is not None and attrs.ProductID != product_id_filter:
                    continue

                preparsed = ctypes.c_void_p()
                feat_len = 0
                usage_page = 0
                usage = 0
                if hid.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
                    try:
                        caps = HIDP_CAPS()
                        if hid.HidP_GetCaps(preparsed, ctypes.byref(caps)) >= 0:
                            feat_len = int(caps.FeatureReportByteLength)
                            usage_page = int(caps.UsagePage)
                            usage = int(caps.Usage)
                    finally:
                        hid.HidD_FreePreparsedData(preparsed)

                if feat_len not in SUPPORTED_REPORT_SIZES:
                    continue

                name_buf = ctypes.create_unicode_buffer(256)
                prod_name = ""
                if hid.HidD_GetProductString(handle, name_buf, ctypes.sizeof(name_buf)):
                    prod_name = name_buf.value.strip()

                results.append(
                    RazerHidDeviceInfo(
                        path=path,
                        vendor_id=int(attrs.VendorID),
                        product_id=int(attrs.ProductID),
                        version_number=int(attrs.VersionNumber),
                        product_name=prod_name or f"Razer 0x{attrs.ProductID:04X}",
                        feature_report_len=feat_len,
                        usage_page=usage_page,
                        usage=usage,
                    )
                )
            finally:
                kernel32.CloseHandle(handle)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(dev_info)

    return results


def send_razer_command(
    path: str,
    packet: bytes,
    *,
    delay_ms: int = 15,
    retries: int = 6,
) -> Optional[ParsedResponse]:
    """Send a 91-byte or 65-byte Protocol 2.5 Feature Report and read the verified response."""
    report_len = len(packet)
    if report_len not in SUPPORTED_REPORT_SIZES:
        raise ValueError(f"Unsupported report size: {report_len}")

    handle = _open_hid_handle(path)
    if not handle:
        return None

    cmd_class = packet[7]
    cmd_id = packet[8]
    try:
        tx_buf = ctypes.create_string_buffer(packet, report_len)
        if not hid.HidD_SetFeature(handle, tx_buf, report_len):
            return None

        last_resp: Optional[ParsedResponse] = None
        for attempt in range(retries):
            wait_ms = delay_ms if attempt == 0 else min(35, delay_ms + attempt * 4)
            time.sleep(wait_ms / 1000.0)
            rx_buf = ctypes.create_string_buffer(report_len)
            rx_buf[0] = packet[0]
            if not hid.HidD_GetFeature(handle, rx_buf, report_len):
                continue
            resp = parse_response(rx_buf.raw)
            last_resp = resp
            if resp.matches(cmd_class, cmd_id) and resp.status not in RETRYABLE_STATUSES:
                return resp
        return last_resp
    finally:
        kernel32.CloseHandle(handle)


def select_target_devices(
    devices: List[RazerHidDeviceInfo],
    *,
    product_id_filter: Optional[int] = None,
    mice_only: bool = True,
) -> List[RazerHidDeviceInfo]:
    """Prefer Razer mouse devices when product_id is not explicitly pinned."""
    if product_id_filter is not None or not mice_only:
        return list(devices)
    mice = [d for d in devices if d.looks_like_mouse]
    return mice if mice else list(devices)


def probe_razer_devices(
    product_id_filter: Optional[int] = None,
    *,
    mice_only: bool = True,
    enumerator: Callable[[Optional[int]], List[RazerHidDeviceInfo]] = enumerate_razer_hid_devices,
    sender: Callable[..., Optional[ParsedResponse]] = send_razer_command,
) -> List[RazerHidDeviceInfo]:
    """Enumerate Razer HID devices and probe working transaction ID + firmware version."""
    candidates = select_target_devices(
        enumerator(product_id_filter),
        product_id_filter=product_id_filter,
        mice_only=mice_only,
    )
    working: List[RazerHidDeviceInfo] = []
    seen_pid_tx = set()

    for dev in candidates:
        for tx_id in DEFAULT_TRANSACTION_IDS:
            pkt = cmd_get_firmware_version(tx_id, report_size=dev.feature_report_len)
            resp = sender(dev.path, pkt, delay_ms=12, retries=4)
            if resp and resp.ok and resp.matches(0x00, 0x81) and len(resp.arguments) >= 2:
                dev.transaction_id = tx_id
                dev.firmware_version = f"v{resp.arguments[0]}.{resp.arguments[1]:02d}"
                dev.probed = True
                key = (dev.product_id, tx_id)
                if key not in seen_pid_tx:
                    seen_pid_tx.add(key)
                    working.append(dev)
                break

    return working if working else candidates


class RazerLightingController:
    """Thread-safe Razer mouse lighting controller with automatic replug recovery."""

    def __init__(
        self,
        product_id: Optional[int] = None,
        transaction_id: Optional[int] = None,
        *,
        mice_only: bool = True,
        prober: Optional[Callable[[], List[RazerHidDeviceInfo]]] = None,
        sender: Callable[..., Optional[ParsedResponse]] = send_razer_command,
    ):
        self.product_id = product_id
        self.forced_tx_id = transaction_id
        self.mice_only = mice_only
        self._prober = prober or (
            lambda: probe_razer_devices(
                product_id_filter=self.product_id, mice_only=self.mice_only, sender=sender
            )
        )
        self._sender = sender
        self._lock = threading.RLock()
        self._devices: List[RazerHidDeviceInfo] = []
        self._last_nonzero_brightness: int = 80
        self._last_effect: Optional[str] = None

    def refresh(self) -> List[RazerHidDeviceInfo]:
        with self._lock:
            self._devices = self._prober()
            if self.forced_tx_id is not None:
                for d in self._devices:
                    d.transaction_id = self.forced_tx_id
            return list(self._devices)

    def _run_with_reprobe(self, op: Callable[[List[RazerHidDeviceInfo]], bool]) -> bool:
        """Run an HID operation under the controller lock; re-probe once on failure."""
        with self._lock:
            if not self._devices:
                self.refresh()
            if self._devices and op(self._devices):
                return True
            # Device may have been unplugged/replugged or woken from wireless sleep
            self.refresh()
            if not self._devices:
                return False
            return op(self._devices)

    def set_device_mode(self, mode: DeviceMode = DeviceMode.NORMAL) -> bool:
        def _op(devices: List[RazerHidDeviceInfo]) -> bool:
            ok_any = False
            for dev in devices:
                pkt = cmd_set_device_mode(mode, 0x00, dev.transaction_id, report_size=dev.feature_report_len)
                resp = self._sender(dev.path, pkt)
                if resp and resp.ok:
                    ok_any = True
            return ok_any

        return self._run_with_reprobe(_op)

    def get_device_mode(self) -> Optional[Tuple[int, int]]:
        with self._lock:
            if not self._devices:
                self.refresh()
            for dev in self._devices:
                pkt = cmd_get_device_mode(dev.transaction_id, report_size=dev.feature_report_len)
                resp = self._sender(dev.path, pkt)
                if resp and resp.ok and len(resp.arguments) >= 2:
                    return resp.arguments[0], resp.arguments[1]
            return None

    def set_brightness(self, brightness_pct: int, zone: str = "all") -> bool:
        pct = max(0, min(100, int(brightness_pct)))
        led_id = LED_ZONE_MAP.get(zone.lower(), LedId.ZERO)

        def _op(devices: List[RazerHidDeviceInfo]) -> bool:
            ok_any = False
            for dev in devices:
                pkt = cmd_chroma_brightness(
                    pct, led_id=led_id, transaction_id=dev.transaction_id, report_size=dev.feature_report_len
                )
                resp = self._sender(dev.path, pkt)
                if resp and resp.ok:
                    ok_any = True
                    continue
                for fallback_led in FALLBACK_LED_ZONES:
                    pkt2 = cmd_classic_brightness(
                        pct, led_id=fallback_led, transaction_id=dev.transaction_id,
                        report_size=dev.feature_report_len,
                    )
                    r2 = self._sender(dev.path, pkt2)
                    if r2 and r2.ok:
                        ok_any = True
            return ok_any

        ok = self._run_with_reprobe(_op)
        if ok and pct > 0:
            self._last_nonzero_brightness = pct
        return ok

    def apply_preset(self, preset: Union[LightingPreset, dict]) -> bool:
        """Apply a LightingPreset (or dict) using Extended Chroma, zone fallback, and Classic fallback."""
        spec = preset if isinstance(preset, LightingPreset) else LightingPreset.from_dict(preset)
        led_id = LED_ZONE_MAP.get(spec.zone, LedId.ZERO)

        def _apply_to_device(dev: RazerHidDeviceInfo) -> bool:
            def _make_chroma(target_led: LedId) -> bytes:
                return cmd_chroma_effect(
                    spec.effect,
                    color=spec.color,
                    color2=spec.color2,
                    direction=spec.direction,
                    speed=spec.speed,
                    led_id=target_led,
                    storage=StorageMode.VARSTORE,
                    transaction_id=dev.transaction_id,
                    report_size=dev.feature_report_len,
                )

            resp = self._sender(dev.path, _make_chroma(led_id))
            if resp and resp.ok:
                return True

            if led_id == LedId.ZERO:
                zone_hit = False
                for z in FALLBACK_LED_ZONES:
                    rz = self._sender(dev.path, _make_chroma(z))
                    if rz and rz.ok:
                        zone_hit = True
                if zone_hit:
                    return True

            # Classic Matrix fallback (Class 0x03, Cmd 0x0A)
            classic_pkt = cmd_classic_effect(
                spec.effect,
                color=spec.color,
                color2=spec.color2,
                direction=spec.direction,
                speed=spec.speed,
                transaction_id=dev.transaction_id,
                report_size=dev.feature_report_len,
            )
            rc = self._sender(dev.path, classic_pkt)
            if rc and rc.ok:
                return True

            # Older non-matrix LED fallback (Class 0x03, Cmd 0x00 / 0x01 / 0x02)
            non_matrix_ok = False
            zones = FALLBACK_LED_ZONES if led_id == LedId.ZERO else (led_id,)
            for z in zones:
                if spec.effect == "off":
                    r = self._sender(
                        dev.path,
                        cmd_classic_led_state(False, led_id=z, transaction_id=dev.transaction_id, report_size=dev.feature_report_len),
                    )
                    if r and r.ok:
                        non_matrix_ok = True
                else:
                    self._sender(
                        dev.path,
                        cmd_classic_led_state(True, led_id=z, transaction_id=dev.transaction_id, report_size=dev.feature_report_len),
                    )
                    if spec.color is not None:
                        self._sender(
                            dev.path,
                            cmd_classic_led_rgb(spec.color, led_id=z, transaction_id=dev.transaction_id, report_size=dev.feature_report_len),
                        )
                    mode_id = {"static": 0x00, "breathing": 0x02, "spectrum": 0x04}.get(spec.effect, 0x00)
                    r = self._sender(
                        dev.path,
                        cmd_classic_led_mode(mode_id, led_id=z, transaction_id=dev.transaction_id, report_size=dev.feature_report_len),
                    )
                    if r and r.ok:
                        non_matrix_ok = True
            return non_matrix_ok

        def _op(devices: List[RazerHidDeviceInfo]) -> bool:
            ok_any = False
            for dev in devices:
                if _apply_to_device(dev):
                    ok_any = True
            return ok_any

        with self._lock:
            target_brightness = spec.brightness
            # Recover brightness automatically when switching from 'off' to an active effect
            if target_brightness is None and spec.effect != "off" and self._last_effect == "off":
                target_brightness = self._last_nonzero_brightness

            if target_brightness is not None:
                self.set_brightness(target_brightness, zone=spec.zone)

            ok = self._run_with_reprobe(_op)
            if ok:
                self._last_effect = spec.effect
            return ok
