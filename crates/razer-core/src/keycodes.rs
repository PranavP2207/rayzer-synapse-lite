//! Win32 virtual-key lookup table and hotkey combo parser (platform-independent).

pub const SUPPORTED_TRIGGERS: &[&str] = &[
    "xbutton1",
    "xbutton2",
    "middle",
    "hwheel_left",
    "hwheel_right",
    "f13",
    "f14",
    "f15",
    "f16",
    "f17",
    "f18",
    "f19",
    "f20",
    "f21",
    "f22",
    "f23",
    "f24",
];

pub fn is_supported_trigger(name: &str) -> bool {
    let lower = name.trim().to_ascii_lowercase();
    SUPPORTED_TRIGGERS.iter().any(|&t| t == lower)
}

pub fn vk_from_name(name: &str) -> Option<u16> {
    let k = name.trim().to_ascii_lowercase();
    let code = match k.as_str() {
        "ctrl" | "control" => 0x11,
        "lctrl" => 0xA2,
        "rctrl" => 0xA3,
        "alt" => 0x12,
        "lalt" => 0xA4,
        "ralt" => 0xA5,
        "shift" => 0x10,
        "lshift" => 0xA0,
        "rshift" => 0xA1,
        "win" | "lwin" => 0x5B,
        "rwin" => 0x5C,
        "tab" => 0x09,
        "enter" | "return" => 0x0D,
        "esc" | "escape" => 0x1B,
        "space" => 0x20,
        "backspace" => 0x08,
        "delete" | "del" => 0x2E,
        "insert" => 0x2D,
        "home" => 0x24,
        "end" => 0x23,
        "pageup" | "pgup" => 0x21,
        "pagedown" | "pgdn" => 0x22,
        "left" => 0x25,
        "up" => 0x26,
        "right" => 0x27,
        "down" => 0x28,
        "printscreen" | "prtsc" => 0x2C,
        "capslock" => 0x14,
        "numlock" => 0x90,
        "scrolllock" => 0x91,
        "apps" | "menu" => 0x5D,
        "vol_mute" | "mute" => 0xAD,
        "vol_down" => 0xAE,
        "vol_up" => 0xAF,
        "media_next" | "next" => 0xB0,
        "media_prev" | "prev" => 0xB1,
        "media_stop" | "stop" => 0xB2,
        "media_play_pause" | "play_pause" => 0xB3,
        "browser_back" => 0xA6,
        "browser_forward" => 0xA7,
        "browser_refresh" => 0xA8,
        "minus" => 0xBD,
        "equal" | "plus" => 0xBB,
        "lbracket" => 0xDB,
        "rbracket" => 0xDD,
        "backslash" => 0xDC,
        "semicolon" => 0xBA,
        "quote" => 0xDE,
        "comma" => 0xBC,
        "period" => 0xBE,
        "slash" => 0xBF,
        "grave" => 0xC0,
        "num_multiply" => 0x6A,
        "num_add" => 0x6B,
        "num_subtract" => 0x6D,
        "num_decimal" => 0x6E,
        "num_divide" => 0x6F,
        _ => {
            let bytes = k.as_bytes();
            if bytes.len() == 1 {
                let b = bytes[0];
                if b.is_ascii_digit() {
                    return Some(b as u16);
                }
                if b.is_ascii_lowercase() {
                    return Some(b.to_ascii_uppercase() as u16);
                }
            }
            if let Some(rest) = k.strip_prefix("num") {
                if rest.len() == 1 && rest.as_bytes()[0].is_ascii_digit() {
                    return Some(0x60 + (rest.as_bytes()[0] - b'0') as u16);
                }
            }
            if let Some(rest) = k.strip_prefix('f') {
                if let Ok(n) = rest.parse::<u16>() {
                    if (1..=24).contains(&n) {
                        return Some(0x6F + n);
                    }
                }
            }
            return None;
        }
    };
    Some(code)
}

pub fn media_vk(command: &str) -> Option<u16> {
    match command.trim().to_ascii_lowercase().as_str() {
        "play_pause" | "next" | "prev" | "stop" | "vol_up" | "vol_down" | "mute" => {
            vk_from_name(command)
        }
        _ => None,
    }
}

pub fn is_extended_vk(vk: u16) -> bool {
    matches!(
        vk,
        0x21..=0x28
            | 0x2D
            | 0x2E
            | 0x5B
            | 0x5C
            | 0x5D
            | 0xA3
            | 0xA5
            | 0xA6..=0xA8
            | 0xAD..=0xB3
    )
}

pub fn parse_hotkey_combo(combo: &str) -> Result<Vec<u16>, String> {
    let parts: Vec<&str> = combo.split('+').map(str::trim).filter(|s| !s.is_empty()).collect();
    if parts.is_empty() {
        return Err("Hotkey combo cannot be empty".to_string());
    }
    let mut vks = Vec::with_capacity(parts.len());
    for part in parts {
        let vk = vk_from_name(part)
            .ok_or_else(|| format!("Unknown key '{part}' in hotkey combo '{combo}'"))?;
        vks.push(vk);
    }
    Ok(vks)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_standard_and_numpad_and_f24_combos() {
        assert_eq!(parse_hotkey_combo("alt+tab").unwrap(), vec![0x12, 0x09]);
        assert_eq!(parse_hotkey_combo("Ctrl + Shift + T").unwrap(), vec![0x11, 0x10, 0x54]);
        assert_eq!(parse_hotkey_combo("win+num5").unwrap(), vec![0x5B, 0x65]);
        assert_eq!(parse_hotkey_combo("f24").unwrap(), vec![0x87]);
        assert!(parse_hotkey_combo("ctrl+bogus").is_err());
        assert!(parse_hotkey_combo("   ").is_err());
    }

    #[test]
    fn validates_triggers_and_media() {
        assert!(is_supported_trigger("XButton1"));
        assert!(is_supported_trigger("f13"));
        assert!(!is_supported_trigger("left_click"));
        assert_eq!(media_vk("vol_up"), Some(0xAF));
        assert_eq!(media_vk("explode"), None);
    }
}
