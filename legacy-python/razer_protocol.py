"""Razer Protocol 2.5 packet builder, preset model, and response parser.

Derived from static inspection of RazerAppEngine v4.0.896:
- electron/Protocol/protocol25Const.js
- electron/Protocol/protocol25.js
- electron/UsbRzDeviceAction.js

Frame layout (90-byte Razer payload; 91 bytes on Windows with leading Report ID;
65-byte variant supported by older/compact interfaces):
  [0]      Windows HID Report ID (0x00)
  [1]      Status (0x00=newCommand, 0x01=busy, 0x02=success, 0x03=failed, 0x04=timeout, 0x05=notSupported)
  [2]      Transaction ID (e.g. 0x1F, 0x3F, 0xFF depending on wired/wireless model)
  [3..4]   Remaining packets (big-endian uint16, normally 0x0000)
  [5]      Protocol type (0x00)
  [6]      Data size (number of argument bytes, 0..80)
  [7]      Command class (0x00=device, 0x03=classic LED, 0x0F=extended Chroma matrix)
  [8]      Command ID
  [9..88]  Arguments (80 bytes, zero-padded)
  [89]     CRC = XOR of bytes [3..88] (payload indices 2..87)
  [90]     Reserved (0x00)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Dict, Iterable, Optional, Tuple

RAZER_VID = 0x1532
REPORT_SIZE_WIN = 91
REPORT_SIZE_ALT = 65
SUPPORTED_REPORT_SIZES = (REPORT_SIZE_WIN, REPORT_SIZE_ALT)
PAYLOAD_SIZE = 90
MAX_ARGS = 80
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")

# Common transaction IDs across wired & wireless Razer mice (probed automatically).
DEFAULT_TRANSACTION_IDS = (0x1F, 0x3F, 0xFF, 0x00)

VALID_EFFECTS = ("off", "none", "static", "breathing", "spectrum", "wave", "reactive")
VALID_DIRECTIONS = ("left", "right", "up", "down", "reverse")

# Map user-friendly speed 1 (fast) .. 4 (slow) to Extended Chroma wave parameter bytes.
WAVE_SPEED_BYTES = {1: 0x14, 2: 0x28, 3: 0x3C, 4: 0x50}


class ProtocolStatus(IntEnum):
    NEW_COMMAND = 0x00
    BUSY = 0x01
    SUCCESS = 0x02
    FAILED = 0x03
    TIMEOUT = 0x04
    NOT_SUPPORTED = 0x05
    CUSTOM_COMMAND_MISMATCH = 0xE1


class LedId(IntEnum):
    """Standard Razer LED zone identifiers."""

    ZERO = 0x00        # All / default matrix zone on Extended Chroma mice
    SCROLL_WHEEL = 0x01
    BATTERY = 0x03
    LOGO = 0x04
    BACKLIGHT = 0x05
    MACRO = 0x07
    GAME = 0x08
    RIGHT_SIDE = 0x10
    LEFT_SIDE = 0x11


LED_ZONE_MAP: Dict[str, LedId] = {
    "all": LedId.ZERO,
    "zero": LedId.ZERO,
    "scroll": LedId.SCROLL_WHEEL,
    "logo": LedId.LOGO,
    "backlight": LedId.BACKLIGHT,
    "underglow": LedId.BACKLIGHT,
    "left": LedId.LEFT_SIDE,
    "right": LedId.RIGHT_SIDE,
}

FALLBACK_LED_ZONES = (
    LedId.LOGO,
    LedId.SCROLL_WHEEL,
    LedId.BACKLIGHT,
    LedId.LEFT_SIDE,
    LedId.RIGHT_SIDE,
)


class StorageMode(IntEnum):
    NO_STORE = 0x00
    VARSTORE = 0x01  # Persist in device onboard variable store


class DeviceMode(IntEnum):
    NORMAL = 0x00   # Hardware/onboard behavior (no Synapse needed)
    FACTORY = 0x02
    DRIVER = 0x03   # Software-controlled mode used by Synapse


@dataclass(frozen=True)
class LightingPreset:
    """Typed, validated mouse lighting configuration."""

    name: str = "Custom"
    effect: str = "static"
    color: Optional[Tuple[int, int, int]] = None
    color2: Optional[Tuple[int, int, int]] = None
    direction: str = "right"
    speed: int = 2
    zone: str = "all"
    brightness: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LightingPreset":
        if not isinstance(data, dict):
            raise ValueError("Lighting preset must be a JSON object")

        effect = str(data.get("effect", "static")).strip().lower()
        if effect not in VALID_EFFECTS:
            raise ValueError(
                f"Unsupported lighting effect {effect!r}. "
                f"Use one of: {', '.join(e for e in VALID_EFFECTS if e != 'none')}."
            )

        raw_color = data.get("color")
        raw_color2 = data.get("color2")
        color = parse_hex_color(str(raw_color)) if raw_color not in (None, "") else None
        color2 = parse_hex_color(str(raw_color2)) if raw_color2 not in (None, "") else None

        if color is None and color2 is not None:
            raise ValueError("Cannot specify 'color2' without primary 'color'")
        if effect in ("static", "reactive") and color is None:
            color = (0, 255, 0)

        direction = str(data.get("direction", "right")).strip().lower()
        if direction not in VALID_DIRECTIONS:
            raise ValueError(f"Unsupported wave direction {direction!r}")

        raw_speed = data.get("speed", 2)
        if isinstance(raw_speed, bool) or not isinstance(raw_speed, int) or not (1 <= raw_speed <= 4):
            raise ValueError(f"Lighting speed must be an integer 1..4, got {raw_speed!r}")

        zone = str(data.get("zone", "all")).strip().lower()
        if zone not in LED_ZONE_MAP:
            raise ValueError(f"Unsupported LED zone {zone!r}. Use one of: {', '.join(sorted(LED_ZONE_MAP))}")

        raw_br = data.get("brightness")
        brightness: Optional[int] = None
        if raw_br is not None:
            if isinstance(raw_br, bool) or not isinstance(raw_br, int) or not (0 <= raw_br <= 100):
                raise ValueError(f"Brightness must be an integer 0..100, got {raw_br!r}")
            brightness = raw_br

        return cls(
            name=str(data.get("name") or f"{effect.title()} Preset"),
            effect="off" if effect == "none" else effect,
            color=color,
            color2=color2,
            direction=direction,
            speed=raw_speed,
            zone=zone,
            brightness=brightness,
        )


@dataclass(frozen=True)
class ParsedResponse:
    status: int
    transaction_id: int
    data_size: int
    command_class: int
    command_id: int
    arguments: bytes
    crc_valid: bool

    @property
    def ok(self) -> bool:
        return self.status == ProtocolStatus.SUCCESS and self.crc_valid

    def matches(self, command_class: int, command_id: int) -> bool:
        return self.command_class == command_class and self.command_id == command_id


def parse_hex_color(color: str) -> Tuple[int, int, int]:
    """Parse '#RRGGBB', 'RRGGBB', or 'r,g,b' into (r, g, b) ints in 0..255."""
    s = color.strip()
    if "," in s:
        parts = [p.strip() for p in s.split(",")]
        if len(parts) != 3 or any(not p.isdigit() for p in parts):
            raise ValueError(f"Invalid RGB color: {color!r}")
        rgb = tuple(int(p) for p in parts)
        if any(not (0 <= c <= 255) for c in rgb):
            raise ValueError(f"RGB components must be 0..255: {color!r}")
        return rgb[0], rgb[1], rgb[2]

    if s.startswith("#"):
        s = s[1:]
    if len(s) != 6 or not all(c in HEX_DIGITS for c in s):
        raise ValueError(f"Expected 6-digit hex color like #00FF88, got {color!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def compute_crc(payload: bytes | bytearray) -> int:
    """Compute Razer Protocol 2.5 XOR checksum over payload bytes [2..len-3]."""
    if len(payload) not in (PAYLOAD_SIZE, REPORT_SIZE_ALT - 1):
        raise ValueError(f"Unsupported payload length: {len(payload)}")
    crc = 0
    for b in payload[2 : len(payload) - 2]:
        crc ^= b
    return crc & 0xFF


def build_packet(
    command_class: int,
    command_id: int,
    args: Iterable[int] = (),
    *,
    transaction_id: int = 0x1F,
    report_id: int = 0x00,
    report_size: int = REPORT_SIZE_WIN,
    include_report_id: bool = True,
) -> bytes:
    """Build a 91-byte (or 65-byte) Windows HID Feature Report."""
    if report_size not in SUPPORTED_REPORT_SIZES:
        raise ValueError(f"Unsupported report size: {report_size}")

    payload_len = report_size - 1
    max_args = payload_len - 10
    arg_bytes = bytes(args)
    if len(arg_bytes) > max_args:
        raise ValueError(f"Arguments exceed {max_args} bytes (got {len(arg_bytes)})")

    payload = bytearray(payload_len)
    payload[0] = ProtocolStatus.NEW_COMMAND
    payload[1] = transaction_id & 0xFF
    payload[2] = 0x00  # remaining_packets hi
    payload[3] = 0x00  # remaining_packets lo
    payload[4] = 0x00  # protocol_type
    payload[5] = len(arg_bytes)
    payload[6] = command_class & 0xFF
    payload[7] = command_id & 0xFF
    payload[8 : 8 + len(arg_bytes)] = arg_bytes
    payload[payload_len - 2] = compute_crc(payload)
    payload[payload_len - 1] = 0x00  # reserved

    if include_report_id:
        return bytes([report_id & 0xFF]) + bytes(payload)
    return bytes(payload)


def parse_response(report: bytes | bytearray) -> ParsedResponse:
    """Parse a 90/91-byte or 65-byte Razer Protocol 2.5 HID feature report."""
    if len(report) in SUPPORTED_REPORT_SIZES:
        payload = bytes(report[1:])
    elif len(report) == PAYLOAD_SIZE:
        payload = bytes(report)
    else:
        raise ValueError(f"Unsupported Razer report length: {len(report)}")

    payload_len = len(payload)
    max_args = payload_len - 10
    expected_crc = compute_crc(payload)
    data_size = min(payload[5], max_args)
    return ParsedResponse(
        status=payload[0],
        transaction_id=payload[1],
        data_size=data_size,
        command_class=payload[6],
        command_id=payload[7],
        arguments=payload[8 : 8 + data_size],
        crc_valid=(payload[payload_len - 2] == expected_crc),
    )


def _normalize_effect_params(
    effect: str,
    color: Optional[Tuple[int, int, int]],
    color2: Optional[Tuple[int, int, int]],
    direction: str,
    speed: int,
) -> Tuple[str, Optional[Tuple[int, int, int]], Optional[Tuple[int, int, int]], int, int]:
    eff = effect.strip().lower()
    if eff not in VALID_EFFECTS:
        raise ValueError(
            f"Unsupported lighting effect {effect!r}. "
            "Use one of: off, static, breathing, spectrum, wave, reactive."
        )
    if eff == "none":
        eff = "off"
    if color is None and color2 is not None:
        raise ValueError("Cannot specify color2 without primary color")
    if eff in ("static", "reactive") and color is None:
        color = (0, 255, 0)
    dir_byte = 0x02 if direction.strip().lower() in ("left", "up", "reverse") else 0x01
    spd = max(1, min(4, int(speed)))
    return eff, color, color2, dir_byte, spd


def _cmd_brightness(
    command_class: int,
    command_id: int,
    brightness_pct: int,
    *,
    led_id: int,
    storage: StorageMode,
    transaction_id: int,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    pct = max(0, min(100, int(brightness_pct)))
    val = round(pct * 255 / 100)
    return build_packet(
        command_class,
        command_id,
        [int(storage), int(led_id), val],
        transaction_id=transaction_id,
        report_size=report_size,
    )


# --- Device Control Commands (Class 0x00) ---


def cmd_get_firmware_version(transaction_id: int = 0x1F, report_size: int = REPORT_SIZE_WIN) -> bytes:
    """Class 0x00, Cmd 0x81 (getFirmwareVersion)."""
    return build_packet(0x00, 0x81, bytes(2), transaction_id=transaction_id, report_size=report_size)


def cmd_get_device_mode(transaction_id: int = 0x1F, report_size: int = REPORT_SIZE_WIN) -> bytes:
    """Class 0x00, Cmd 0x84 (getDeviceMode)."""
    return build_packet(0x00, 0x84, bytes(2), transaction_id=transaction_id, report_size=report_size)


def cmd_set_device_mode(
    mode: DeviceMode = DeviceMode.NORMAL,
    param: int = 0x00,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Class 0x00, Cmd 0x04 (setDeviceMode)."""
    return build_packet(
        0x00, 0x04, [int(mode), param & 0xFF], transaction_id=transaction_id, report_size=report_size
    )


# --- Extended Matrix / Chroma Lighting Commands (Class 0x0F, Cmd 0x02 / 0x04) ---


def cmd_chroma_brightness(
    brightness_pct: int,
    *,
    led_id: int = LedId.ZERO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Set brightness (0..100%) via Extended Matrix (Class 0x0F, Cmd 0x04)."""
    return _cmd_brightness(
        0x0F, 0x04, brightness_pct, led_id=led_id, storage=storage,
        transaction_id=transaction_id, report_size=report_size,
    )


def cmd_chroma_effect(
    effect: str,
    *,
    color: Optional[Tuple[int, int, int]] = (0, 255, 0),
    color2: Optional[Tuple[int, int, int]] = None,
    direction: str = "right",
    speed: int = 2,
    led_id: int = LedId.ZERO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Build Extended Chroma Matrix effect packet (Class 0x0F, Cmd 0x02)."""
    eff, c1, c2, dir_byte, spd = _normalize_effect_params(effect, color, color2, direction, speed)
    st = int(storage)
    led = int(led_id)

    if eff == "off":
        args = [st, led, 0x00, 0x00, 0x00, 0x00]
    elif eff == "static":
        assert c1 is not None
        args = [st, led, 0x01, 0x00, 0x00, 0x01, c1[0], c1[1], c1[2]]
    elif eff == "breathing":
        if c1 is not None and c2 is not None:
            args = [st, led, 0x02, 0x02, 0x00, 0x02, c1[0], c1[1], c1[2], c2[0], c2[1], c2[2]]
        elif c1 is not None:
            args = [st, led, 0x02, 0x01, 0x00, 0x01, c1[0], c1[1], c1[2]]
        else:
            args = [st, led, 0x02, 0x00, 0x00, 0x00]
    elif eff == "spectrum":
        args = [st, led, 0x03, 0x00, 0x00, 0x00]
    elif eff == "wave":
        wave_speed = WAVE_SPEED_BYTES.get(spd, 0x28)
        args = [st, led, 0x04, dir_byte, wave_speed, 0x00]
    else:  # reactive
        assert c1 is not None
        args = [st, led, 0x05, 0x00, spd, 0x01, c1[0], c1[1], c1[2]]

    return build_packet(0x0F, 0x02, args, transaction_id=transaction_id, report_size=report_size)


# --- Classic LED Matrix & Non-Matrix Fallback Commands (Class 0x03) ---


def cmd_classic_brightness(
    brightness_pct: int,
    *,
    led_id: int = LedId.LOGO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Fallback brightness for older Class 0x03 devices (Class 0x03, Cmd 0x03)."""
    return _cmd_brightness(
        0x03, 0x03, brightness_pct, led_id=led_id, storage=storage,
        transaction_id=transaction_id, report_size=report_size,
    )


def cmd_classic_effect(
    effect: str,
    *,
    color: Optional[Tuple[int, int, int]] = (0, 255, 0),
    color2: Optional[Tuple[int, int, int]] = None,
    direction: str = "right",
    speed: int = 2,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Fallback Classic Matrix effect packet (Class 0x03, Cmd 0x0A)."""
    eff, c1, c2, dir_byte, spd = _normalize_effect_params(effect, color, color2, direction, speed)

    if eff == "off":
        args = [0x00]
    elif eff == "wave":
        args = [0x01, dir_byte]
    elif eff == "reactive":
        assert c1 is not None
        args = [0x02, spd, c1[0], c1[1], c1[2]]
    elif eff == "breathing":
        if c1 is not None and c2 is not None:
            args = [0x03, 0x02, c1[0], c1[1], c1[2], c2[0], c2[1], c2[2]]
        elif c1 is not None:
            args = [0x03, 0x01, c1[0], c1[1], c1[2]]
        else:
            args = [0x03, 0x03]
    elif eff == "spectrum":
        args = [0x04]
    else:  # static
        assert c1 is not None
        args = [0x06, c1[0], c1[1], c1[2]]

    return build_packet(0x03, 0x0A, args, transaction_id=transaction_id, report_size=report_size)


def cmd_classic_led_state(
    on: bool,
    *,
    led_id: int = LedId.LOGO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Older non-matrix LED power toggle (Class 0x03, Cmd 0x00, protocol25.js setLedState)."""
    return build_packet(
        0x03, 0x00, [int(storage), int(led_id), 0x01 if on else 0x00],
        transaction_id=transaction_id, report_size=report_size,
    )


def cmd_classic_led_rgb(
    color: Tuple[int, int, int],
    *,
    led_id: int = LedId.LOGO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Older non-matrix LED static RGB color (Class 0x03, Cmd 0x01)."""
    return build_packet(
        0x03, 0x01, [int(storage), int(led_id), color[0], color[1], color[2]],
        transaction_id=transaction_id, report_size=report_size,
    )


def cmd_classic_led_mode(
    mode_id: int,
    *,
    led_id: int = LedId.LOGO,
    storage: StorageMode = StorageMode.VARSTORE,
    transaction_id: int = 0x1F,
    report_size: int = REPORT_SIZE_WIN,
) -> bytes:
    """Older non-matrix LED effect mode (Class 0x03, Cmd 0x02: 0=static, 2=breathing, 4=spectrum)."""
    return build_packet(
        0x03, 0x02, [int(storage), int(led_id), mode_id & 0xFF],
        transaction_id=transaction_id, report_size=report_size,
    )
