//! Typed configuration schema, validation, per-app resolution, and atomic JSON persistence.

use razer_core::keycodes::{is_supported_trigger, media_vk, parse_hotkey_combo};
use razer_core::protocol::{LedId, LightingEffect, Rgb, WaveDirection};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

pub const SUPPORTED_MOUSE_COMMANDS: &[&str] = &["double_click", "middle_click", "back", "forward"];

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct AppConfig {
    pub device: DeviceConfig,
    pub bindings: BTreeMap<String, ActionConfig>,
    pub per_app_bindings: BTreeMap<String, BTreeMap<String, ActionConfig>>,
    pub lighting: LightingConfig,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct DeviceConfig {
    pub product_id: Option<String>,
    pub transaction_id: Option<String>,
    pub mice_only: bool,
    pub apply_lighting_on_start: bool,
    pub ensure_normal_mode_on_start: bool,
}

impl Default for DeviceConfig {
    fn default() -> Self {
        Self {
            product_id: None,
            transaction_id: None,
            mice_only: true,
            apply_lighting_on_start: true,
            ensure_normal_mode_on_start: true,
        }
    }
}

impl DeviceConfig {
    pub fn parsed_product_id(&self) -> Result<Option<u16>, String> {
        parse_optional_hex_u16(self.product_id.as_deref(), "product_id")
    }

    pub fn parsed_transaction_id(&self) -> Result<Option<u8>, String> {
        parse_optional_hex_u8(self.transaction_id.as_deref(), "transaction_id")
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ActionConfig {
    Passthrough,
    SwitchApp,
    CycleApps {
        #[serde(default = "default_next")]
        direction: String,
    },
    TaskView,
    DesktopPrev,
    DesktopNext,
    FocusApp {
        exe: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        launch: Option<String>,
    },
    Hotkey {
        keys: String,
        #[serde(default)]
        hold: bool,
    },
    Media {
        command: String,
    },
    Mouse {
        command: String,
    },
    LightingNext,
}

fn default_next() -> String {
    "next".to_string()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct LightingPresetConfig {
    pub name: String,
    pub effect: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub color: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub color2: Option<String>,
    pub direction: String,
    pub speed: u8,
    pub zone: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub brightness: Option<u8>,
}

impl Default for LightingPresetConfig {
    fn default() -> Self {
        Self {
            name: "Razer Green Static".to_string(),
            effect: "static".to_string(),
            color: Some("#00FF00".to_string()),
            color2: None,
            direction: "right".to_string(),
            speed: 2,
            zone: "all".to_string(),
            brightness: Some(80),
        }
    }
}

impl LightingPresetConfig {
    pub fn to_protocol_effect(&self) -> Result<(LightingEffect, LedId), String> {
        let led = LedId::from_zone_name(&self.zone)?;
        if !(1..=4).contains(&self.speed) {
            return Err(format!("Lighting speed must be 1..4, got {}", self.speed));
        }
        if let Some(br) = self.brightness {
            if br > 100 {
                return Err(format!("Brightness must be 0..100, got {br}"));
            }
        }
        let c1 = match self.color.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            Some(h) => Some(Rgb::parse_hex(h)?),
            None => None,
        };
        let c2 = match self.color2.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            Some(h) => Some(Rgb::parse_hex(h)?),
            None => None,
        };
        if c1.is_none() && c2.is_some() {
            return Err("Cannot specify color2 without primary color".to_string());
        }

        let eff = match self.effect.trim().to_ascii_lowercase().as_str() {
            "off" | "none" => LightingEffect::Off,
            "static" => LightingEffect::Static(c1.unwrap_or(Rgb::new(0, 255, 0))),
            "breathing" => match (c1, c2) {
                (Some(a), Some(b)) => LightingEffect::BreathingDual(a, b),
                (Some(a), None) => LightingEffect::BreathingSingle(a),
                _ => LightingEffect::BreathingRandom,
            },
            "spectrum" => LightingEffect::Spectrum,
            "wave" => LightingEffect::Wave {
                direction: WaveDirection::from_str_lossy(&self.direction),
                speed: self.speed,
            },
            "reactive" => LightingEffect::Reactive {
                color: c1.unwrap_or(Rgb::new(0, 255, 0)),
                speed: self.speed,
            },
            other => return Err(format!("Unsupported lighting effect '{other}'")),
        };
        Ok((eff, led))
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct LightingConfig {
    pub active_preset: usize,
    pub presets: Vec<LightingPresetConfig>,
}

impl Default for LightingConfig {
    fn default() -> Self {
        Self {
            active_preset: 0,
            presets: vec![
                LightingPresetConfig {
                    name: "Razer Green Static".into(),
                    effect: "static".into(),
                    color: Some("#00FF00".into()),
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Cyber Cyan Static".into(),
                    effect: "static".into(),
                    color: Some("#00D8FF".into()),
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Spectrum Cycle".into(),
                    effect: "spectrum".into(),
                    color: None,
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Random Breathing".into(),
                    effect: "breathing".into(),
                    color: None,
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Dual Breath (Cyan / Ember)".into(),
                    effect: "breathing".into(),
                    color: Some("#00D8FF".into()),
                    color2: Some("#FF6B2B".into()),
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "RGB Wave".into(),
                    effect: "wave".into(),
                    color: None,
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Reactive Crimson".into(),
                    effect: "reactive".into(),
                    color: Some("#FF2244".into()),
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(80),
                },
                LightingPresetConfig {
                    name: "Lights Off".into(),
                    effect: "off".into(),
                    color: None,
                    color2: None,
                    direction: "right".into(),
                    speed: 2,
                    zone: "all".into(),
                    brightness: Some(0),
                },
            ],
        }
    }
}

impl Default for AppConfig {
    fn default() -> Self {
        let mut bindings = BTreeMap::new();
        bindings.insert("xbutton1".into(), ActionConfig::SwitchApp);
        bindings.insert(
            "xbutton2".into(),
            ActionConfig::CycleApps { direction: "next".into() },
        );
        bindings.insert("middle".into(), ActionConfig::Passthrough);
        bindings.insert("hwheel_left".into(), ActionConfig::Passthrough);
        bindings.insert("hwheel_right".into(), ActionConfig::Passthrough);
        bindings.insert("f13".into(), ActionConfig::LightingNext);

        Self {
            device: DeviceConfig::default(),
            bindings,
            per_app_bindings: BTreeMap::new(),
            lighting: LightingConfig::default(),
        }
    }
}

fn parse_optional_hex_u16(raw: Option<&str>, field: &str) -> Result<Option<u16>, String> {
    let Some(s) = raw.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(None);
    };
    let parsed = if let Some(hex) = s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
        u16::from_str_radix(hex, 16)
    } else {
        s.parse::<u16>()
    };
    parsed.map(Some).map_err(|_| format!("Invalid {field}: '{s}'"))
}

fn parse_optional_hex_u8(raw: Option<&str>, field: &str) -> Result<Option<u8>, String> {
    let Some(s) = raw.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(None);
    };
    let parsed = if let Some(hex) = s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
        u8::from_str_radix(hex, 16)
    } else {
        s.parse::<u8>()
    };
    parsed.map(Some).map_err(|_| format!("Invalid {field}: '{s}'"))
}

pub fn validate_action(prefix: &str, trigger: &str, action: &ActionConfig) -> Result<(), String> {
    if !is_supported_trigger(trigger) {
        return Err(format!("{prefix}.{trigger}: unsupported trigger"));
    }
    match action {
        ActionConfig::Hotkey { keys, .. } => {
            parse_hotkey_combo(keys).map_err(|e| format!("{prefix}.{trigger}: {e}"))?;
        }
        ActionConfig::FocusApp { exe, .. } => {
            if exe.trim().is_empty() {
                return Err(format!("{prefix}.{trigger}: focus_app requires non-empty exe"));
            }
        }
        ActionConfig::Media { command } => {
            if media_vk(command).is_none() {
                return Err(format!("{prefix}.{trigger}: unsupported media command '{command}'"));
            }
        }
        ActionConfig::Mouse { command } => {
            let lower = command.trim().to_ascii_lowercase();
            if !SUPPORTED_MOUSE_COMMANDS.iter().any(|&c| c == lower) {
                return Err(format!("{prefix}.{trigger}: unsupported mouse command '{command}'"));
            }
        }
        _ => {}
    }
    Ok(())
}

pub fn validate_config(cfg: &AppConfig) -> Result<(), String> {
    cfg.device.parsed_product_id()?;
    cfg.device.parsed_transaction_id()?;
    for (trigger, action) in &cfg.bindings {
        validate_action("bindings", trigger, action)?;
    }
    for (app, map) in &cfg.per_app_bindings {
        for (trigger, action) in map {
            validate_action(&format!("per_app_bindings.{app}"), trigger, action)?;
        }
    }
    for (idx, preset) in cfg.lighting.presets.iter().enumerate() {
        preset
            .to_protocol_effect()
            .map_err(|e| format!("lighting.presets[{idx}]: {e}"))?;
    }
    Ok(())
}

pub fn resolve_binding_for_app(
    cfg: &AppConfig,
    trigger: &str,
    foreground_exe: Option<&str>,
) -> Option<ActionConfig> {
    let trig_lower = trigger.trim().to_ascii_lowercase();
    if let Some(exe) = foreground_exe {
        let exe_lower = exe.to_ascii_lowercase();
        if let Some((_, app_map)) = cfg
            .per_app_bindings
            .iter()
            .find(|(k, _)| k.to_ascii_lowercase() == exe_lower)
        {
            if let Some((_, act)) = app_map
                .iter()
                .find(|(k, _)| k.to_ascii_lowercase() == trig_lower)
            {
                return match act {
                    ActionConfig::Passthrough => None,
                    other => Some(other.clone()),
                };
            }
        }
    }

    cfg.bindings
        .iter()
        .find(|(k, _)| k.to_ascii_lowercase() == trig_lower)
        .and_then(|(_, act)| match act {
            ActionConfig::Passthrough => None,
            other => Some(other.clone()),
        })
}

pub fn default_config_path() -> PathBuf {
    #[cfg(windows)]
    if let Ok(appdata) = std::env::var("APPDATA") {
        return PathBuf::from(appdata)
            .join("RayzerSynapseLite")
            .join("config.json");
    }
    PathBuf::from("config.json")
}

pub fn load_config(path: &Path) -> AppConfig {
    if !path.exists() {
        let cfg = AppConfig::default();
        let _ = save_config_atomic(path, &cfg);
        return cfg;
    }
    match fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<AppConfig>(&s).ok())
    {
        Some(cfg) => cfg,
        None => AppConfig::default(),
    }
}

pub fn save_config_atomic(path: &Path, cfg: &AppConfig) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent).map_err(|e| format!("create_dir_all: {e}"))?;
        }
    }
    let json = serde_json::to_string_pretty(cfg).map_err(|e| format!("serialize: {e}"))?;
    let tmp = path.with_extension("json.tmp");
    fs::write(&tmp, format!("{json}\n")).map_err(|e| format!("write tmp: {e}"))?;
    fs::rename(&tmp, path).map_err(|e| format!("rename tmp: {e}"))?;
    Ok(())
}
