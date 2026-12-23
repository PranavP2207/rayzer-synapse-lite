//! Thread-safe Windows USB HID transport & Razer Protocol 2.5 lighting controller.

use crate::config::{DeviceConfig, LightingPresetConfig};
use razer_core::protocol::{
    cmd_chroma_brightness, cmd_chroma_effect, cmd_classic_brightness, cmd_classic_effect,
    cmd_classic_led_mode, cmd_classic_led_rgb, cmd_classic_led_state, cmd_get_device_mode,
    cmd_get_firmware_version, cmd_set_device_mode, parse_response, DeviceMode, LedId,
    LightingEffect, ParsedResponse, StorageMode, DEFAULT_TRANSACTION_IDS, FALLBACK_LED_ZONES,
    RAZER_VID, REPORT_SIZE_ALT, REPORT_SIZE_WIN,
};
use serde::Serialize;
use std::sync::Mutex;

const MOUSE_HINTS: &[&str] = &[
    "mouse", "deathadder", "viper", "basilisk", "naga", "cobra", "orochi", "mamba",
    "lancehead", "atheris", "taipan", "abyssus", "pro click",
];
const NON_MOUSE_HINTS: &[&str] = &[
    "keyboard", "blackwidow", "huntsman", "ornata", "cynosa", "headset", "kraken",
    "blackshark", "barracuda", "firefly", "goliathus", "seiren", "kiyo", "nommo",
    "leviathan", "chroma addressable",
];

#[derive(Debug, Clone, Serialize)]
pub struct RazerDeviceInfo {
    pub path: String,
    pub vendor_id: u16,
    pub product_id: u16,
    pub product_name: String,
    pub feature_report_len: usize,
    pub usage_page: u16,
    pub usage: u16,
    pub transaction_id: u8,
    pub firmware_version: String,
    pub probed: bool,
    pub looks_like_mouse: bool,
}

impl RazerDeviceInfo {
    pub fn classify_mouse(name: &str, usage_page: u16, usage: u16) -> bool {
        let lower = name.to_ascii_lowercase();
        if MOUSE_HINTS.iter().any(|k| lower.contains(k)) {
            return true;
        }
        if NON_MOUSE_HINTS.iter().any(|k| lower.contains(k)) {
            return false;
        }
        usage_page == 0x01 && usage == 0x02
    }
}

struct ControllerInner {
    product_id: Option<u16>,
    forced_tx_id: Option<u8>,
    mice_only: bool,
    devices: Vec<RazerDeviceInfo>,
    last_nonzero_brightness: u8,
    last_effect: Option<String>,
}

pub struct RazerLightingController {
    inner: Mutex<ControllerInner>,
}

impl RazerLightingController {
    pub fn new(dev_cfg: &DeviceConfig) -> Self {
        Self {
            inner: Mutex::new(ControllerInner {
                product_id: dev_cfg.parsed_product_id().ok().flatten(),
                forced_tx_id: dev_cfg.parsed_transaction_id().ok().flatten(),
                mice_only: dev_cfg.mice_only,
                devices: Vec::new(),
                last_nonzero_brightness: 80,
                last_effect: None,
            }),
        }
    }

    pub fn update_device_config(&self, dev_cfg: &DeviceConfig) {
        if let Ok(mut g) = self.inner.lock() {
            g.product_id = dev_cfg.parsed_product_id().ok().flatten();
            g.forced_tx_id = dev_cfg.parsed_transaction_id().ok().flatten();
            g.mice_only = dev_cfg.mice_only;
            g.devices.clear();
        }
    }

    pub fn probe(&self) -> Vec<RazerDeviceInfo> {
        let Ok(mut g) = self.inner.lock() else {
            return Vec::new();
        };
        let mut devs = probe_razer_devices(g.product_id, g.mice_only);
        if let Some(tx) = g.forced_tx_id {
            for d in &mut devs {
                d.transaction_id = tx;
            }
        }
        g.devices = devs.clone();
        devs
    }

    fn with_reprobe<F>(&self, mut op: F) -> bool
    where
        F: FnMut(&[RazerDeviceInfo]) -> (bool, bool),
    {
        let Ok(mut g) = self.inner.lock() else {
            return false;
        };
        if g.devices.is_empty() {
            g.devices = probe_razer_devices(g.product_id, g.mice_only);
            if let Some(tx) = g.forced_tx_id {
                for d in &mut g.devices {
                    d.transaction_id = tx;
                }
            }
        }
        if !g.devices.is_empty() {
            let (ok, device_responded) = op(&g.devices);
            if ok {
                return true;
            }
            // Do not re-probe and flood the mouse if it already responded (e.g. NotSupported)
            if device_responded {
                return false;
            }
        }
        // Re-probe once on transport/IO failure (unplug/replug or wireless wake)
        g.devices = probe_razer_devices(g.product_id, g.mice_only);
        if let Some(tx) = g.forced_tx_id {
            for d in &mut g.devices {
                d.transaction_id = tx;
            }
        }
        !g.devices.is_empty() && op(&g.devices).0
    }

    pub fn set_device_mode(&self, mode: DeviceMode) -> bool {
        self.with_reprobe(|devices| {
            let mut ok_any = false;
            let mut responded_any = false;
            for dev in devices {
                if let Ok(pkt) = cmd_set_device_mode(mode, dev.transaction_id, dev.feature_report_len) {
                    if let Some(r) = send_razer_command(&dev.path, &pkt, 15, 6) {
                        responded_any = true;
                        if r.ok() {
                            ok_any = true;
                        }
                    }
                }
            }
            (ok_any, responded_any)
        })
    }

    #[allow(dead_code)]
    pub fn get_device_mode(&self) -> Option<(u8, u8)> {
        let Ok(mut g) = self.inner.lock() else {
            return None;
        };
        if g.devices.is_empty() {
            g.devices = probe_razer_devices(g.product_id, g.mice_only);
        }
        for dev in &g.devices {
            if let Ok(pkt) = cmd_get_device_mode(dev.transaction_id, dev.feature_report_len) {
                if let Some(resp) = send_razer_command(&dev.path, &pkt, 15, 6) {
                    if resp.ok() && resp.arguments.len() >= 2 {
                        return Some((resp.arguments[0], resp.arguments[1]));
                    }
                }
            }
        }
        None
    }

    pub fn set_brightness(&self, pct: u8, zone: &str) -> bool {
        let led = LedId::from_zone_name(zone).unwrap_or(LedId::Zero);
        let pct = pct.min(100);
        let ok = self.with_reprobe(|devices| send_brightness_to_devices(devices, pct, led));
        if ok && pct > 0 {
            if let Ok(mut g) = self.inner.lock() {
                g.last_nonzero_brightness = pct;
            }
        }
        ok
    }

    pub fn apply_preset(&self, preset: &LightingPresetConfig) -> Result<bool, String> {
        let (effect, led) = preset.to_protocol_effect()?;
        let eff_name = preset.effect.trim().to_ascii_lowercase();

        let target_brightness = {
            let Ok(g) = self.inner.lock() else {
                return Err("HID controller lock poisoned".to_string());
            };
            match preset.brightness {
                Some(b) => Some(b),
                None if eff_name != "off" && g.last_effect.as_deref() == Some("off") => {
                    Some(g.last_nonzero_brightness)
                }
                None => None,
            }
        };

        if let Some(br) = target_brightness {
            self.set_brightness(br, &preset.zone);
        }

        let ok = self.with_reprobe(|devices| {
            let mut ok_any = false;
            let mut responded_any = false;
            for dev in devices {
                let (ok_d, resp_d) = apply_effect_to_device(dev, effect, led);
                if ok_d {
                    ok_any = true;
                }
                if resp_d {
                    responded_any = true;
                }
            }
            (ok_any, responded_any)
        });

        if ok {
            if let Ok(mut g) = self.inner.lock() {
                g.last_effect = Some(eff_name);
            }
        }
        Ok(ok)
    }
}

fn send_brightness_to_devices(devices: &[RazerDeviceInfo], pct: u8, led: LedId) -> (bool, bool) {
    let mut ok_any = false;
    let mut responded_any = false;
    for dev in devices {
        // Known single-zone mice like DeathAdder Essential (0x0098) use LedId::Logo directly
        let target_led = if led == LedId::Zero && dev.product_id == 0x0098 {
            LedId::Logo
        } else {
            led
        };
        if let Ok(pkt) = cmd_chroma_brightness(
            pct,
            target_led,
            StorageMode::VarStore,
            dev.transaction_id,
            dev.feature_report_len,
        ) {
            if let Some(r) = send_razer_command(&dev.path, &pkt, 15, 6) {
                responded_any = true;
                if r.ok() {
                    ok_any = true;
                    continue;
                }
            }
        }
        if target_led == LedId::Zero {
            let mut zone_hit = false;
            for &z in &FALLBACK_LED_ZONES {
                if let Ok(pkt_z) = cmd_chroma_brightness(
                    pct,
                    z,
                    StorageMode::VarStore,
                    dev.transaction_id,
                    dev.feature_report_len,
                ) {
                    if let Some(r) = send_razer_command(&dev.path, &pkt_z, 15, 6) {
                        responded_any = true;
                        if r.ok() {
                            zone_hit = true;
                        }
                    }
                }
            }
            if zone_hit {
                ok_any = true;
                continue;
            }
        }
        let classic_zones: &[LedId] = if target_led == LedId::Zero {
            &FALLBACK_LED_ZONES
        } else {
            &[target_led]
        };
        for &z in classic_zones {
            if let Ok(pkt2) = cmd_classic_brightness(
                pct,
                z,
                StorageMode::VarStore,
                dev.transaction_id,
                dev.feature_report_len,
            ) {
                if let Some(r) = send_razer_command(&dev.path, &pkt2, 15, 6) {
                    responded_any = true;
                    if r.ok() {
                        ok_any = true;
                    }
                }
            }
        }
    }
    (ok_any, responded_any)
}

fn apply_effect_to_device(
    dev: &RazerDeviceInfo,
    effect: LightingEffect,
    led: LedId,
) -> (bool, bool) {
    let mut responded_any = false;
    // Known single-zone mice like DeathAdder Essential (0x0098) use LedId::Logo directly
    let target_led = if led == LedId::Zero && dev.product_id == 0x0098 {
        LedId::Logo
    } else {
        led
    };

    if let Ok(pkt) = cmd_chroma_effect(
        effect,
        target_led,
        StorageMode::VarStore,
        dev.transaction_id,
        dev.feature_report_len,
    ) {
        if let Some(r) = send_razer_command(&dev.path, &pkt, 15, 6) {
            responded_any = true;
            if r.ok() {
                return (true, true);
            }
        }
    }

    if target_led == LedId::Zero {
        let mut zone_hit = false;
        for &z in &FALLBACK_LED_ZONES {
            if let Ok(pkt) = cmd_chroma_effect(
                effect,
                z,
                StorageMode::VarStore,
                dev.transaction_id,
                dev.feature_report_len,
            ) {
                if let Some(r) = send_razer_command(&dev.path, &pkt, 15, 6) {
                    responded_any = true;
                    if r.ok() {
                        zone_hit = true;
                    }
                }
            }
        }
        if zone_hit {
            return (true, true);
        }
    }

    if let Ok(classic_pkt) = cmd_classic_effect(effect, dev.transaction_id, dev.feature_report_len) {
        if let Some(r) = send_razer_command(&dev.path, &classic_pkt, 15, 6) {
            responded_any = true;
            if r.ok() {
                return (true, true);
            }
        }
    }

    // Older non-matrix LED fallback (Class 0x03, Cmd 0x00 / 0x01 / 0x02)
    let mut non_matrix_ok = false;
    let zones: &[LedId] = if target_led == LedId::Zero {
        &FALLBACK_LED_ZONES
    } else {
        &[target_led]
    };
    for &z in zones {
        match effect {
            LightingEffect::Off => {
                if let Ok(p) = cmd_classic_led_state(false, z, StorageMode::VarStore, dev.transaction_id, dev.feature_report_len) {
                    if let Some(r) = send_razer_command(&dev.path, &p, 15, 6) {
                        responded_any = true;
                        if r.ok() {
                            non_matrix_ok = true;
                        }
                    }
                }
            }
            other => {
                if let Ok(p) = cmd_classic_led_state(true, z, StorageMode::VarStore, dev.transaction_id, dev.feature_report_len) {
                    if send_razer_command(&dev.path, &p, 15, 4).is_some() {
                        responded_any = true;
                    }
                }
                let maybe_rgb = match other {
                    LightingEffect::Static(c)
                    | LightingEffect::BreathingSingle(c)
                    | LightingEffect::BreathingDual(c, _)
                    | LightingEffect::Reactive { color: c, .. } => Some(c),
                    _ => None,
                };
                if let Some(c) = maybe_rgb {
                    if let Ok(p) = cmd_classic_led_rgb(c, z, StorageMode::VarStore, dev.transaction_id, dev.feature_report_len) {
                        if send_razer_command(&dev.path, &p, 15, 4).is_some() {
                            responded_any = true;
                        }
                    }
                }
                let mode_id = match other {
                    LightingEffect::Spectrum => 0x04,
                    LightingEffect::BreathingRandom
                    | LightingEffect::BreathingSingle(_)
                    | LightingEffect::BreathingDual(_, _) => 0x02,
                    _ => 0x00,
                };
                if let Ok(p) = cmd_classic_led_mode(mode_id, z, StorageMode::VarStore, dev.transaction_id, dev.feature_report_len) {
                    if let Some(r) = send_razer_command(&dev.path, &p, 15, 6) {
                        responded_any = true;
                        if r.ok() {
                            non_matrix_ok = true;
                        }
                    }
                }
            }
        }
    }
    (non_matrix_ok, responded_any)
}

// --- Windows HID Backend ---

#[cfg(windows)]
fn open_hid_handle(path: &str) -> Option<windows_sys::Win32::Foundation::HANDLE> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Foundation::{GENERIC_READ, GENERIC_WRITE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::Storage::FileSystem::{
        CreateFileW, FILE_SHARE_READ, FILE_SHARE_WRITE, OPEN_EXISTING,
    };

    let wide: Vec<u16> = OsStr::new(path).encode_wide().chain(Some(0)).collect();
    for access in [0u32, GENERIC_READ | GENERIC_WRITE] {
        let handle = unsafe {
            CreateFileW(
                wide.as_ptr(),
                access,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                std::ptr::null(),
                OPEN_EXISTING,
                0,
                std::ptr::null_mut(),
            )
        };
        if !handle.is_null() && handle != INVALID_HANDLE_VALUE {
            return Some(handle);
        }
    }
    None
}

#[cfg(windows)]
fn enumerate_razer_hid_devices(product_id_filter: Option<u16>) -> Vec<RazerDeviceInfo> {
    use std::collections::HashSet;
    use std::mem::{size_of, zeroed};
    use windows_sys::core::GUID;
    use windows_sys::Win32::Devices::DeviceAndDriverInstallation::{
        SetupDiDestroyDeviceInfoList, SetupDiEnumDeviceInterfaces, SetupDiGetClassDevsW,
        SetupDiGetDeviceInterfaceDetailW, DIGCF_DEVICEINTERFACE, DIGCF_PRESENT,
        SP_DEVICE_INTERFACE_DATA,
    };
    use windows_sys::Win32::Devices::HumanInterfaceDevice::{
        HidD_FreePreparsedData, HidD_GetAttributes, HidD_GetHidGuid, HidD_GetPreparsedData,
        HidD_GetProductString, HidP_GetCaps, HIDD_ATTRIBUTES, HIDP_CAPS, PHIDP_PREPARSED_DATA,
    };
    use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};

    let mut hid_guid: GUID = unsafe { zeroed() };
    unsafe { HidD_GetHidGuid(&mut hid_guid) };

    let dev_info = unsafe {
        SetupDiGetClassDevsW(
            &hid_guid,
            std::ptr::null(),
            std::ptr::null_mut(),
            DIGCF_PRESENT | DIGCF_DEVICEINTERFACE,
        )
    };
    if dev_info == 0 || dev_info == INVALID_HANDLE_VALUE as isize {
        return Vec::new();
    }

    let mut results = Vec::new();
    let mut seen_paths = HashSet::new();
    let cb_size: u32 = if size_of::<usize>() == 8 { 8 } else { 6 };

    let mut idx = 0u32;
    loop {
        let mut iface: SP_DEVICE_INTERFACE_DATA = unsafe { zeroed() };
        iface.cbSize = size_of::<SP_DEVICE_INTERFACE_DATA>() as u32;
        let ok = unsafe {
            SetupDiEnumDeviceInterfaces(dev_info, std::ptr::null(), &hid_guid, idx, &mut iface)
        };
        if ok == 0 {
            break;
        }
        idx += 1;

        let mut req_size = 0u32;
        unsafe {
            SetupDiGetDeviceInterfaceDetailW(
                dev_info,
                &iface,
                std::ptr::null_mut(),
                0,
                &mut req_size,
                std::ptr::null_mut(),
            );
        }
        if req_size < cb_size {
            continue;
        }

        let mut buf = vec![0u8; req_size as usize];
        buf[0..4].copy_from_slice(&cb_size.to_ne_bytes());

        let detail_ok = unsafe {
            SetupDiGetDeviceInterfaceDetailW(
                dev_info,
                &iface,
                buf.as_mut_ptr().cast(),
                req_size,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            )
        };
        if detail_ok == 0 {
            continue;
        }

        let utf16: Vec<u16> = buf[4..]
            .chunks_exact(2)
            .map(|c| u16::from_ne_bytes([c[0], c[1]]))
            .take_while(|&w| w != 0)
            .collect();
        let path = String::from_utf16_lossy(&utf16);
        if path.is_empty() || !seen_paths.insert(path.clone()) {
            continue;
        }

        let Some(handle) = open_hid_handle(&path) else {
            continue;
        };

        let mut attrs: HIDD_ATTRIBUTES = unsafe { zeroed() };
        attrs.Size = size_of::<HIDD_ATTRIBUTES>() as u32;
        let got_attrs = unsafe { HidD_GetAttributes(handle, &mut attrs) } != 0;

        if got_attrs
            && attrs.VendorID == RAZER_VID
            && product_id_filter.map_or(true, |p| p == attrs.ProductID)
        {
            let mut preparsed: PHIDP_PREPARSED_DATA = unsafe { zeroed() };
            let mut feat_len = 0usize;
            let mut usage_page = 0u16;
            let mut usage = 0u16;
            if unsafe { HidD_GetPreparsedData(handle, &mut preparsed) } != 0 {
                let mut caps: HIDP_CAPS = unsafe { zeroed() };
                if unsafe { HidP_GetCaps(preparsed, &mut caps) } >= 0 {
                    feat_len = caps.FeatureReportByteLength as usize;
                    usage_page = caps.UsagePage;
                    usage = caps.Usage;
                }
                unsafe { HidD_FreePreparsedData(preparsed) };
            }

            if feat_len == REPORT_SIZE_WIN || feat_len == REPORT_SIZE_ALT {
                let mut name_buf = [0u16; 256];
                let prod_name = if unsafe {
                    HidD_GetProductString(
                        handle,
                        name_buf.as_mut_ptr().cast(),
                        (name_buf.len() * 2) as u32,
                    )
                } != 0
                {
                    let len = name_buf.iter().position(|&c| c == 0).unwrap_or(name_buf.len());
                    String::from_utf16_lossy(&name_buf[..len]).trim().to_string()
                } else {
                    String::new()
                };
                let display = if prod_name.is_empty() {
                    format!("Razer 0x{:04X}", attrs.ProductID)
                } else {
                    prod_name
                };
                let looks_like_mouse =
                    RazerDeviceInfo::classify_mouse(&display, usage_page, usage);
                results.push(RazerDeviceInfo {
                    path,
                    vendor_id: attrs.VendorID,
                    product_id: attrs.ProductID,
                    product_name: display,
                    feature_report_len: feat_len,
                    usage_page,
                    usage,
                    transaction_id: 0x1F,
                    firmware_version: String::new(),
                    probed: false,
                    looks_like_mouse,
                });
            }
        }
        unsafe { CloseHandle(handle) };
    }

    unsafe { SetupDiDestroyDeviceInfoList(dev_info) };
    results
}

#[cfg(windows)]
fn send_razer_command(
    path: &str,
    packet: &[u8],
    delay_ms: u64,
    retries: usize,
) -> Option<ParsedResponse> {
    use std::thread::sleep;
    use std::time::Duration;
    use windows_sys::Win32::Devices::HumanInterfaceDevice::{HidD_GetFeature, HidD_SetFeature};
    use windows_sys::Win32::Foundation::CloseHandle;

    let report_len = packet.len();
    if report_len != REPORT_SIZE_WIN && report_len != REPORT_SIZE_ALT {
        return None;
    }
    let handle = open_hid_handle(path)?;
    let cmd_class = packet[7];
    let cmd_id = packet[8];

    let mut tx = packet.to_vec();
    let set_ok = unsafe { HidD_SetFeature(handle, tx.as_mut_ptr().cast(), report_len as u32) } != 0;
    if !set_ok {
        unsafe { CloseHandle(handle) };
        return None;
    }

    let mut last_resp = None;
    for attempt in 0..retries {
        let wait = if attempt == 0 {
            delay_ms
        } else {
            (delay_ms + (attempt as u64) * 4).min(35)
        };
        sleep(Duration::from_millis(wait));
        let mut rx = vec![0u8; report_len];
        rx[0] = packet[0];
        if unsafe { HidD_GetFeature(handle, rx.as_mut_ptr().cast(), report_len as u32) } == 0 {
            continue;
        }
        if let Ok(resp) = parse_response(&rx) {
            let done = resp.matches(cmd_class, cmd_id) && !resp.status.is_retryable();
            last_resp = Some(resp);
            if done {
                break;
            }
        }
    }

    unsafe { CloseHandle(handle) };
    // Match RazerAppEngine's sleepTimeBetweenOut pacing (5 ms) so mi_00 firmware never gets flooded
    sleep(Duration::from_millis(5));
    last_resp
}

#[cfg(windows)]
pub fn probe_razer_devices(product_id_filter: Option<u16>, mice_only: bool) -> Vec<RazerDeviceInfo> {
    use std::collections::HashSet;

    let all = enumerate_razer_hid_devices(product_id_filter);
    let candidates: Vec<RazerDeviceInfo> = if product_id_filter.is_some() || !mice_only {
        all
    } else {
        let mice: Vec<RazerDeviceInfo> = all.iter().filter(|d| d.looks_like_mouse).cloned().collect();
        if mice.is_empty() { all } else { mice }
    };

    let mut working = Vec::new();
    let mut seen = HashSet::new();
    for mut dev in candidates.clone() {
        for tx in DEFAULT_TRANSACTION_IDS {
            if let Ok(pkt) = cmd_get_firmware_version(tx, dev.feature_report_len) {
                if let Some(resp) = send_razer_command(&dev.path, &pkt, 12, 4) {
                    if resp.ok() && resp.matches(0x00, 0x81) && resp.arguments.len() >= 2 {
                        dev.transaction_id = tx;
                        dev.firmware_version =
                            format!("v{}.{:02}", resp.arguments[0], resp.arguments[1]);
                        dev.probed = true;
                        if seen.insert((dev.product_id, tx)) {
                            working.push(dev);
                        }
                        break;
                    }
                }
            }
        }
    }

    if working.is_empty() { candidates } else { working }
}

// --- Non-Windows stubs (for Linux/macOS compile checks) ---

#[cfg(not(windows))]
fn send_razer_command(
    _path: &str,
    _packet: &[u8],
    _delay_ms: u64,
    _retries: usize,
) -> Option<ParsedResponse> {
    None
}

#[cfg(not(windows))]
pub fn probe_razer_devices(_product_id_filter: Option<u16>, _mice_only: bool) -> Vec<RazerDeviceInfo> {
    Vec::new()
}
