//! Razer Protocol 2.5 packet builder and response parser.
//!
//! Frame layout (91-byte Windows HID Feature Report; 65-byte compact variant also supported):
//!   [0]      Windows Report ID (0x00)
//!   [1]      Status (0x00=NewCommand, 0x01=Busy, 0x02=Success, 0x03=Failed, 0x04=Timeout, 0x05=NotSupported)
//!   [2]      Transaction ID (e.g. 0x1F, 0x3F, 0xFF, 0x00)
//!   [3..5]   Remaining packets (big-endian u16, 0x0000)
//!   [5]      Protocol type (0x00)
//!   [6]      Data size (argument byte count)
//!   [7]      Command class (0x00=Device, 0x03=Classic LED, 0x0F=Extended Chroma)
//!   [8]      Command ID
//!   [9..N-2] Arguments (zero-padded)
//!   [N-2]    CRC = XOR of payload bytes [2..payload_len-2] (report bytes [3..N-2])
//!   [N-1]    Reserved (0x00)

pub const RAZER_VID: u16 = 0x1532;
pub const REPORT_SIZE_WIN: usize = 91;
pub const REPORT_SIZE_ALT: usize = 65;
pub const DEFAULT_TRANSACTION_IDS: [u8; 4] = [0x1F, 0x3F, 0xFF, 0x00];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum ProtocolStatus {
    NewCommand = 0x00,
    Busy = 0x01,
    Success = 0x02,
    Failed = 0x03,
    Timeout = 0x04,
    NotSupported = 0x05,
    CustomCommandMismatch = 0xE1,
}

impl ProtocolStatus {
    pub fn from_u8(v: u8) -> Self {
        match v {
            0x00 => Self::NewCommand,
            0x01 => Self::Busy,
            0x02 => Self::Success,
            0x04 => Self::Timeout,
            0x05 => Self::NotSupported,
            0xE1 => Self::CustomCommandMismatch,
            _ => Self::Failed,
        }
    }

    pub fn is_retryable(self) -> bool {
        matches!(self, Self::NewCommand | Self::Busy | Self::Timeout)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum LedId {
    Zero = 0x00,
    ScrollWheel = 0x01,
    Battery = 0x03,
    Logo = 0x04,
    Backlight = 0x05,
    Macro = 0x07,
    Game = 0x08,
    RightSide = 0x10,
    LeftSide = 0x11,
}

pub const FALLBACK_LED_ZONES: [LedId; 5] = [
    LedId::Logo,
    LedId::ScrollWheel,
    LedId::Backlight,
    LedId::LeftSide,
    LedId::RightSide,
];

impl LedId {
    pub fn from_zone_name(zone: &str) -> Result<Self, String> {
        match zone.trim().to_ascii_lowercase().as_str() {
            "all" | "zero" => Ok(Self::Zero),
            "scroll" => Ok(Self::ScrollWheel),
            "logo" => Ok(Self::Logo),
            "backlight" | "underglow" => Ok(Self::Backlight),
            "left" => Ok(Self::LeftSide),
            "right" => Ok(Self::RightSide),
            other => Err(format!("Unsupported LED zone '{other}'")),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum StorageMode {
    NoStore = 0x00,
    VarStore = 0x01,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum DeviceMode {
    Normal = 0x00,
    Factory = 0x02,
    Driver = 0x03,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rgb {
    pub r: u8,
    pub g: u8,
    pub b: u8,
}

impl Rgb {
    pub const fn new(r: u8, g: u8, b: u8) -> Self {
        Self { r, g, b }
    }

    pub fn parse_hex(input: &str) -> Result<Self, String> {
        let s = input.trim();
        let hex = s.strip_prefix('#').unwrap_or(s);
        if hex.len() != 6 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(format!("Expected 6-digit hex color like #00FF88, got '{input}'"));
        }
        let r = u8::from_str_radix(&hex[0..2], 16).map_err(|e| e.to_string())?;
        let g = u8::from_str_radix(&hex[2..4], 16).map_err(|e| e.to_string())?;
        let b = u8::from_str_radix(&hex[4..6], 16).map_err(|e| e.to_string())?;
        Ok(Self { r, g, b })
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum WaveDirection {
    Right = 0x01,
    Left = 0x02,
}

impl WaveDirection {
    pub fn from_str_lossy(s: &str) -> Self {
        match s.trim().to_ascii_lowercase().as_str() {
            "left" | "up" | "reverse" => Self::Left,
            _ => Self::Right,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LightingEffect {
    Off,
    Static(Rgb),
    BreathingRandom,
    BreathingSingle(Rgb),
    BreathingDual(Rgb, Rgb),
    Spectrum,
    Wave { direction: WaveDirection, speed: u8 },
    Reactive { color: Rgb, speed: u8 },
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ParsedResponse {
    pub status: ProtocolStatus,
    pub transaction_id: u8,
    pub data_size: u8,
    pub command_class: u8,
    pub command_id: u8,
    pub arguments: Vec<u8>,
    pub crc_valid: bool,
}

impl ParsedResponse {
    pub fn ok(&self) -> bool {
        self.status == ProtocolStatus::Success && self.crc_valid
    }

    pub fn matches(&self, cmd_class: u8, cmd_id: u8) -> bool {
        self.command_class == cmd_class && self.command_id == cmd_id
    }
}

pub fn compute_crc(payload: &[u8]) -> Result<u8, String> {
    if payload.len() != REPORT_SIZE_WIN - 1 && payload.len() != REPORT_SIZE_ALT - 1 {
        return Err(format!("Unsupported Razer payload length: {}", payload.len()));
    }
    let mut crc = 0u8;
    for &b in &payload[2..payload.len() - 2] {
        crc ^= b;
    }
    Ok(crc)
}

pub fn build_packet(
    cmd_class: u8,
    cmd_id: u8,
    args: &[u8],
    transaction_id: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    if report_size != REPORT_SIZE_WIN && report_size != REPORT_SIZE_ALT {
        return Err(format!("Unsupported report size: {report_size}"));
    }
    let payload_len = report_size - 1;
    let max_args = payload_len - 10;
    if args.len() > max_args {
        return Err(format!("Arguments exceed {max_args} bytes (got {})", args.len()));
    }

    let mut payload = vec![0u8; payload_len];
    payload[0] = ProtocolStatus::NewCommand as u8;
    payload[1] = transaction_id;
    payload[5] = args.len() as u8;
    payload[6] = cmd_class;
    payload[7] = cmd_id;
    payload[8..8 + args.len()].copy_from_slice(args);
    payload[payload_len - 2] = compute_crc(&payload)?;

    let mut report = Vec::with_capacity(report_size);
    report.push(0x00); // Windows HID Report ID
    report.extend_from_slice(&payload);
    Ok(report)
}

pub fn parse_response(report: &[u8]) -> Result<ParsedResponse, String> {
    let payload = match report.len() {
        REPORT_SIZE_WIN | REPORT_SIZE_ALT => &report[1..],
        90 => report,
        n => return Err(format!("Unsupported Razer report length: {n}")),
    };
    let payload_len = payload.len();
    let max_args = payload_len - 10;
    let expected_crc = compute_crc(payload)?;
    let data_size = (payload[5] as usize).min(max_args);

    Ok(ParsedResponse {
        status: ProtocolStatus::from_u8(payload[0]),
        transaction_id: payload[1],
        data_size: data_size as u8,
        command_class: payload[6],
        command_id: payload[7],
        arguments: payload[8..8 + data_size].to_vec(),
        crc_valid: payload[payload_len - 2] == expected_crc,
    })
}

pub fn cmd_get_firmware_version(tx: u8, report_size: usize) -> Result<Vec<u8>, String> {
    build_packet(0x00, 0x81, &[0x00, 0x00], tx, report_size)
}

pub fn cmd_get_device_mode(tx: u8, report_size: usize) -> Result<Vec<u8>, String> {
    build_packet(0x00, 0x84, &[0x00, 0x00], tx, report_size)
}

pub fn cmd_set_device_mode(mode: DeviceMode, tx: u8, report_size: usize) -> Result<Vec<u8>, String> {
    build_packet(0x00, 0x04, &[mode as u8, 0x00], tx, report_size)
}

fn brightness_byte(pct: u8) -> u8 {
    let clamped = pct.min(100) as u16;
    ((clamped * 255 + 50) / 100) as u8
}

fn wave_speed_byte(speed: u8) -> u8 {
    match speed.clamp(1, 4) {
        1 => 0x14,
        2 => 0x28,
        3 => 0x3C,
        _ => 0x50,
    }
}

pub fn cmd_chroma_brightness(
    pct: u8,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    build_packet(0x0F, 0x04, &[storage as u8, led as u8, brightness_byte(pct)], tx, report_size)
}

pub fn cmd_classic_brightness(
    pct: u8,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    build_packet(0x03, 0x03, &[storage as u8, led as u8, brightness_byte(pct)], tx, report_size)
}

pub fn cmd_chroma_effect(
    effect: LightingEffect,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    let st = storage as u8;
    let l = led as u8;
    let args: Vec<u8> = match effect {
        LightingEffect::Off => vec![st, l, 0x00, 0x00, 0x00, 0x00],
        LightingEffect::Static(c) => vec![st, l, 0x01, 0x00, 0x00, 0x01, c.r, c.g, c.b],
        LightingEffect::BreathingRandom => vec![st, l, 0x02, 0x00, 0x00, 0x00],
        LightingEffect::BreathingSingle(c) => vec![st, l, 0x02, 0x01, 0x00, 0x01, c.r, c.g, c.b],
        LightingEffect::BreathingDual(c1, c2) => {
            vec![st, l, 0x02, 0x02, 0x00, 0x02, c1.r, c1.g, c1.b, c2.r, c2.g, c2.b]
        }
        LightingEffect::Spectrum => vec![st, l, 0x03, 0x00, 0x00, 0x00],
        LightingEffect::Wave { direction, speed } => {
            vec![st, l, 0x04, direction as u8, wave_speed_byte(speed), 0x00]
        }
        LightingEffect::Reactive { color, speed } => {
            vec![st, l, 0x05, 0x00, speed.clamp(1, 4), 0x01, color.r, color.g, color.b]
        }
    };
    build_packet(0x0F, 0x02, &args, tx, report_size)
}

pub fn cmd_classic_effect(
    effect: LightingEffect,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    let args: Vec<u8> = match effect {
        LightingEffect::Off => vec![0x00],
        LightingEffect::Wave { direction, .. } => vec![0x01, direction as u8],
        LightingEffect::Reactive { color, speed } => {
            vec![0x02, speed.clamp(1, 4), color.r, color.g, color.b]
        }
        LightingEffect::BreathingSingle(c) => vec![0x03, 0x01, c.r, c.g, c.b],
        LightingEffect::BreathingDual(c1, c2) => {
            vec![0x03, 0x02, c1.r, c1.g, c1.b, c2.r, c2.g, c2.b]
        }
        LightingEffect::BreathingRandom => vec![0x03, 0x03],
        LightingEffect::Spectrum => vec![0x04],
        LightingEffect::Static(c) => vec![0x06, c.r, c.g, c.b],
    };
    build_packet(0x03, 0x0A, &args, tx, report_size)
}

pub fn cmd_classic_led_state(
    on: bool,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    build_packet(0x03, 0x00, &[storage as u8, led as u8, u8::from(on)], tx, report_size)
}

pub fn cmd_classic_led_rgb(
    color: Rgb,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    build_packet(0x03, 0x01, &[storage as u8, led as u8, color.r, color.g, color.b], tx, report_size)
}

pub fn cmd_classic_led_mode(
    mode_id: u8,
    led: LedId,
    storage: StorageMode,
    tx: u8,
    report_size: usize,
) -> Result<Vec<u8>, String> {
    build_packet(0x03, 0x02, &[storage as u8, led as u8, mode_id], tx, report_size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn set_device_mode_matches_razer_protocol25_js() {
        let pkt = cmd_set_device_mode(DeviceMode::Normal, 0x1F, REPORT_SIZE_WIN).unwrap();
        assert_eq!(pkt.len(), REPORT_SIZE_WIN);
        assert_eq!(pkt[0], 0x00);
        assert_eq!((pkt[6], pkt[7], pkt[8]), (2, 0, 4));
        assert_eq!(pkt[9], 0x00);
        assert_eq!(pkt[89], compute_crc(&pkt[1..]).unwrap());
    }

    #[test]
    fn report_65_bytes_roundtrip_and_bad_crc_rejected() {
        let mut rx = cmd_get_firmware_version(0x3F, REPORT_SIZE_ALT).unwrap();
        rx[1] = ProtocolStatus::Success as u8;
        rx[9] = 1;
        rx[10] = 7;
        rx[63] = compute_crc(&rx[1..]).unwrap();

        let parsed = parse_response(&rx).unwrap();
        assert!(parsed.ok());
        assert_eq!(parsed.arguments, vec![1, 7]);

        rx[63] ^= 0xFF;
        let bad = parse_response(&rx).unwrap();
        assert!(!bad.crc_valid);
        assert!(!bad.ok());
    }

    #[test]
    fn chroma_and_classic_effects_encode_expected_bytes() {
        let st = cmd_chroma_effect(
            LightingEffect::Static(Rgb::new(0x12, 0x34, 0x56)),
            LedId::Zero,
            StorageMode::VarStore,
            0x3F,
            REPORT_SIZE_WIN,
        )
        .unwrap();
        assert_eq!((st[7], st[8]), (0x0F, 0x02));
        assert_eq!(&st[9..18], &[1, 0, 1, 0, 0, 1, 0x12, 0x34, 0x56]);

        let rand = cmd_chroma_effect(
            LightingEffect::BreathingRandom,
            LedId::Zero,
            StorageMode::VarStore,
            0x1F,
            REPORT_SIZE_WIN,
        )
        .unwrap();
        assert_eq!(&rand[9..15], &[1, 0, 2, 0, 0, 0]);

        let wave = cmd_chroma_effect(
            LightingEffect::Wave { direction: WaveDirection::Left, speed: 1 },
            LedId::Zero,
            StorageMode::VarStore,
            0x1F,
            REPORT_SIZE_WIN,
        )
        .unwrap();
        assert_eq!(&wave[9..15], &[1, 0, 4, 2, 0x14, 0]);

        let classic = cmd_classic_effect(LightingEffect::Spectrum, 0xFF, REPORT_SIZE_WIN).unwrap();
        assert_eq!((classic[7], classic[8]), (0x03, 0x0A));
        assert_eq!(classic[9], 0x04);
    }

    #[test]
    fn strict_hex_color_validation() {
        assert_eq!(Rgb::parse_hex("#00FF88").unwrap(), Rgb::new(0, 255, 136));
        assert_eq!(Rgb::parse_hex("ff00aa").unwrap(), Rgb::new(255, 0, 170));
        for bad in ["-10000", "+10000", "#12345", "GGGGGG", " 00FF0"] {
            assert!(Rgb::parse_hex(bad).is_err(), "expected error for {bad}");
        }
    }

    #[test]
    fn brightness_scales_cleanly() {
        let full = cmd_chroma_brightness(100, LedId::Logo, StorageMode::VarStore, 0x1F, REPORT_SIZE_WIN).unwrap();
        assert_eq!(&full[9..12], &[1, LedId::Logo as u8, 255]);
        let half = cmd_chroma_brightness(50, LedId::Zero, StorageMode::VarStore, 0x1F, REPORT_SIZE_WIN).unwrap();
        assert_eq!(half[11], 128);
    }
}
