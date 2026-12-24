//! Native Rust Win32 low-level mouse & F13-F24 remapper with smart app switching.
//!
//! Architecture:
//! - Low-level hooks (`WH_MOUSE_LL`, `WH_KEYBOARD_LL`) run on a dedicated OS thread,
//!   read config via `Arc<RwLock<AppConfig>>` (never blocking on disk/HID I/O), and
//!   forward matched actions over an `mpsc::Sender` to a separate worker thread.
//! - `cycle_apps` snapshots live visible non-cloaked windows (`DWMWA_CLOAKED`) so
//!   repeated presses walk all open windows without Z-order oscillation.

use crate::config::{resolve_binding_for_app, ActionConfig, AppConfig};
use razer_core::keycodes::{is_extended_vk, media_vk, parse_hotkey_combo};
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc, Mutex, OnceLock, RwLock};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TriggerPhase {
    Down,
    Up,
}

#[cfg(windows)]
enum WorkerMsg {
    Activity(String),
    Action(ActionConfig, TriggerPhase),
}

pub struct MouseRemapper {
    enabled: Arc<AtomicBool>,
    notify_ui: Arc<AtomicBool>,
    #[cfg(windows)]
    hook_tid: Arc<std::sync::atomic::AtomicU32>,
}

impl MouseRemapper {
    pub fn start(
        config: Arc<RwLock<AppConfig>>,
        on_lighting_next: Arc<dyn Fn() + Send + Sync>,
        on_trigger: Arc<dyn Fn(&str) + Send + Sync>,
    ) -> Self {
        let enabled = Arc::new(AtomicBool::new(true));
        let notify_ui = Arc::new(AtomicBool::new(false));
        #[cfg(windows)]
        let hook_tid = Arc::new(std::sync::atomic::AtomicU32::new(0));

        #[cfg(windows)]
        {
            let (tx, rx) = mpsc::channel::<WorkerMsg>();
            let lighting_cb = on_lighting_next.clone();
            let trigger_cb = on_trigger.clone();
            std::thread::Builder::new()
                .name("action-worker".into())
                .spawn(move || win_impl::worker_loop(rx, lighting_cb, trigger_cb))
                .ok();

            let _ = win_impl::HOOK_STATE.set(win_impl::HookState {
                config,
                enabled: enabled.clone(),
                notify_ui: notify_ui.clone(),
                tx,
                suppressed: Mutex::new(HashMap::new()),
                last_hwheel: Mutex::new(Instant::now() - Duration::from_secs(10)),
            });

            let tid_out = hook_tid.clone();
            std::thread::Builder::new()
                .name("win32-hooks".into())
                .spawn(move || win_impl::hook_loop(tid_out))
                .ok();
        }

        #[cfg(not(windows))]
        let _ = (config, on_lighting_next, on_trigger);

        Self {
            enabled,
            notify_ui,
            #[cfg(windows)]
            hook_tid,
        }
    }

    pub fn set_ui_listening(&self, val: bool) {
        self.notify_ui.store(val, Ordering::Relaxed);
    }

    pub fn is_enabled(&self) -> bool {
        self.enabled.load(Ordering::Relaxed)
    }

    pub fn set_enabled(&self, val: bool) {
        self.enabled.store(val, Ordering::Relaxed);
        #[cfg(windows)]
        if !val {
            win_impl::release_all_suppressed();
        }
    }

    pub fn stop(&self) {
        #[cfg(windows)]
        {
            win_impl::release_all_suppressed();
            let tid = self.hook_tid.swap(0, Ordering::SeqCst);
            if tid != 0 {
                unsafe {
                    windows_sys::Win32::UI::WindowsAndMessaging::PostThreadMessageW(
                        tid,
                        windows_sys::Win32::UI::WindowsAndMessaging::WM_QUIT,
                        0,
                        0,
                    );
                }
            }
        }
    }
}

#[cfg(windows)]
mod win_impl {
    use super::*;
    use std::mem::{size_of, zeroed};
    use std::path::Path;
    use std::process::Command;
    use std::sync::atomic::AtomicU32;
    use windows_sys::Win32::Foundation::{CloseHandle, BOOL, HWND, LPARAM, LRESULT, WPARAM};
    use windows_sys::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED};
    use windows_sys::Win32::System::Threading::{
        GetCurrentThreadId, OpenProcess, QueryFullProcessImageNameW,
        PROCESS_QUERY_LIMITED_INFORMATION,
    };
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
        MapVirtualKeyW, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, INPUT_MOUSE, KEYBDINPUT,
        KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, MAPVK_VK_TO_VSC, MOUSEEVENTF_LEFTDOWN,
        MOUSEEVENTF_LEFTUP, MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, MOUSEEVENTF_XDOWN,
        MOUSEEVENTF_XUP, MOUSEINPUT,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        AllowSetForegroundWindow, BringWindowToTop, CallNextHookEx, DispatchMessageW, EnumWindows,
        GetForegroundWindow, GetMessageW, GetWindow, GetWindowLongPtrW, GetWindowTextLengthW,
        GetWindowThreadProcessId, IsIconic, IsWindow, IsWindowVisible, PeekMessageW,
        SetForegroundWindow, SetWindowsHookExW, ShowWindow, TranslateMessage, UnhookWindowsHookEx,
        GWL_EXSTYLE, GW_OWNER, KBDLLHOOKSTRUCT, LLKHF_INJECTED, LLMHF_INJECTED, MSG,
        MSLLHOOKSTRUCT, PM_NOREMOVE, SW_RESTORE, WH_KEYBOARD_LL, WH_MOUSE_LL, WM_KEYDOWN, WM_KEYUP,
        WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MOUSEHWHEEL, WM_SYSKEYDOWN, WM_SYSKEYUP, WM_XBUTTONDOWN,
        WM_XBUTTONUP, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW, XBUTTON1, XBUTTON2,
    };

    const HWHEEL_DEBOUNCE: Duration = Duration::from_millis(180);
    const CYCLE_SESSION_TIMEOUT: Duration = Duration::from_millis(3500);
    const KEY_REPEAT_STALE_TIMEOUT: Duration = Duration::from_secs(2);
    const COMBO_HOLD_MS: u64 = 15;
    const ASFW_ANY: u32 = u32::MAX;

    pub struct HookState {
        pub config: Arc<RwLock<AppConfig>>,
        pub enabled: Arc<AtomicBool>,
        pub notify_ui: Arc<AtomicBool>,
        pub tx: mpsc::Sender<WorkerMsg>,
        pub suppressed: Mutex<HashMap<String, (ActionConfig, Instant)>>,
        pub last_hwheel: Mutex<Instant>,
    }

    pub static HOOK_STATE: OnceLock<HookState> = OnceLock::new();

    /// Releases any currently held `hold: true` hotkey actions so keys never stay stuck
    /// when remapping is paused or the app shuts down.
    pub fn release_all_suppressed() {
        if let Some(state) = HOOK_STATE.get() {
            if let Ok(mut map) = state.suppressed.lock() {
                for (_, (action, _)) in map.drain() {
                    if matches!(action, ActionConfig::Hotkey { hold: true, .. }) {
                        let _ = state.tx.send(WorkerMsg::Action(action, TriggerPhase::Up));
                    }
                }
            }
        }
    }

    fn get_exe_for_hwnd(hwnd: HWND) -> Option<String> {
        if hwnd.is_null() {
            return None;
        }
        let mut pid = 0u32;
        unsafe { GetWindowThreadProcessId(hwnd, &mut pid) };
        if pid == 0 {
            return None;
        }
        let hproc = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
        if hproc.is_null() {
            return None;
        }
        let mut buf = [0u16; 512];
        let mut len = buf.len() as u32;
        let ok = unsafe { QueryFullProcessImageNameW(hproc, 0, buf.as_mut_ptr(), &mut len) } != 0;
        unsafe { CloseHandle(hproc) };
        if !ok || len == 0 {
            return None;
        }
        let full = String::from_utf16_lossy(&buf[..len as usize]);
        Path::new(&full)
            .file_name()
            .map(|f| f.to_string_lossy().to_ascii_lowercase())
    }

    fn is_cloaked(hwnd: HWND) -> bool {
        let mut cloaked: u32 = 0;
        let hr = unsafe {
            DwmGetWindowAttribute(
                hwnd,
                DWMWA_CLOAKED as u32,
                (&mut cloaked as *mut u32).cast(),
                size_of::<u32>() as u32,
            )
        };
        hr == 0 && cloaked != 0
    }

    fn list_switchable_windows() -> Vec<(isize, String)> {
        unsafe extern "system" fn enum_cb(hwnd: HWND, lparam: LPARAM) -> BOOL {
            let wins = &mut *(lparam as *mut Vec<(isize, String)>);
            if IsWindowVisible(hwnd) == 0 || GetWindowTextLengthW(hwnd) <= 0 || is_cloaked(hwnd) {
                return 1;
            }
            let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32;
            if (ex & WS_EX_TOOLWINDOW) != 0 && (ex & WS_EX_APPWINDOW) == 0 {
                return 1;
            }
            if !GetWindow(hwnd, GW_OWNER).is_null() && (ex & WS_EX_APPWINDOW) == 0 {
                return 1;
            }
            let exe = get_exe_for_hwnd(hwnd).unwrap_or_default();
            if matches!(
                exe.as_str(),
                "shellexperiencehost.exe"
                    | "textinputhost.exe"
                    | "searchhost.exe"
                    | "startmenuexperiencehost.exe"
            ) {
                return 1;
            }
            wins.push((hwnd as isize, exe));
            1
        }

        let mut wins: Vec<(isize, String)> = Vec::new();
        unsafe {
            EnumWindows(Some(enum_cb), (&mut wins as *mut Vec<(isize, String)>) as LPARAM);
        }
        wins
    }

    fn activate_window(hwnd_raw: isize) -> bool {
        let hwnd = hwnd_raw as HWND;
        if hwnd.is_null() {
            return false;
        }
        unsafe {
            if IsWindow(hwnd) == 0 {
                return false;
            }
            if GetForegroundWindow() == hwnd {
                return true;
            }
            if IsIconic(hwnd) != 0 {
                ShowWindow(hwnd, SW_RESTORE);
            }
            // Unlock Windows Foreground Lock *before* calling SetForegroundWindow so Windows
            // grants focus on the first call instead of failing and flashing the taskbar icon.
            // KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP on VK_MENU unlocks focus without opening
            // the target app's Alt menu bar.
            let _ = AllowSetForegroundWindow(ASFW_ANY);
            let unlock = INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: 0x12,
                        wScan: MapVirtualKeyW(0x12, MAPVK_VK_TO_VSC) as u16,
                        dwFlags: KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP,
                        time: 0,
                        dwExtraInfo: 0,
                    },
                },
            };
            send_inputs(&[unlock]);
            let ok = SetForegroundWindow(hwnd) != 0;
            let _ = BringWindowToTop(hwnd);
            ok || GetForegroundWindow() == hwnd
        }
    }

    fn make_key_input(vk: u16, keyup: bool) -> INPUT {
        let mut flags = 0u32;
        if is_extended_vk(vk) {
            flags |= KEYEVENTF_EXTENDEDKEY;
        }
        if keyup {
            flags |= KEYEVENTF_KEYUP;
        }
        let scan = unsafe { MapVirtualKeyW(vk as u32, MAPVK_VK_TO_VSC) as u16 };
        INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: vk,
                    wScan: scan,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        }
    }

    fn send_inputs(inputs: &[INPUT]) {
        if inputs.is_empty() {
            return;
        }
        unsafe {
            SendInput(inputs.len() as u32, inputs.as_ptr(), size_of::<INPUT>() as i32);
        }
    }

    fn send_key_combo(vks: &[u16]) {
        if vks.is_empty() {
            return;
        }
        let downs: Vec<INPUT> = vks.iter().map(|&vk| make_key_input(vk, false)).collect();
        let ups: Vec<INPUT> = vks.iter().rev().map(|&vk| make_key_input(vk, true)).collect();
        if vks.len() == 1 {
            let mut seq = Vec::with_capacity(2);
            seq.extend(downs);
            seq.extend(ups);
            send_inputs(&seq);
            return;
        }
        // Brief hold on the worker thread ensures Windows shell shortcuts (Alt+Tab, Ctrl+Alt+Tab,
        // Win+Tab, Win+Ctrl+Arrows) and games/Electron apps never drop zero-millisecond chords.
        send_inputs(&downs);
        std::thread::sleep(Duration::from_millis(COMBO_HOLD_MS));
        send_inputs(&ups);
    }

    fn make_mouse_input(flags: u32, data: u32) -> INPUT {
        INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx: 0,
                    dy: 0,
                    mouseData: data,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        }
    }

    fn send_mouse_cmd(command: &str) {
        match command.trim().to_ascii_lowercase().as_str() {
            "double_click" => {
                send_inputs(&[
                    make_mouse_input(MOUSEEVENTF_LEFTDOWN, 0),
                    make_mouse_input(MOUSEEVENTF_LEFTUP, 0),
                ]);
                std::thread::sleep(Duration::from_millis(COMBO_HOLD_MS));
                send_inputs(&[
                    make_mouse_input(MOUSEEVENTF_LEFTDOWN, 0),
                    make_mouse_input(MOUSEEVENTF_LEFTUP, 0),
                ]);
            }
            "middle_click" => send_inputs(&[
                make_mouse_input(MOUSEEVENTF_MIDDLEDOWN, 0),
                make_mouse_input(MOUSEEVENTF_MIDDLEUP, 0),
            ]),
            "back" => send_inputs(&[
                make_mouse_input(MOUSEEVENTF_XDOWN, XBUTTON1 as u32),
                make_mouse_input(MOUSEEVENTF_XUP, XBUTTON1 as u32),
            ]),
            "forward" => send_inputs(&[
                make_mouse_input(MOUSEEVENTF_XDOWN, XBUTTON2 as u32),
                make_mouse_input(MOUSEEVENTF_XUP, XBUTTON2 as u32),
            ]),
            _ => {}
        }
    }

    fn split_command_line(cmd: &str) -> Vec<String> {
        let mut parts = Vec::new();
        let mut cur = String::new();
        let mut in_quotes = false;
        for ch in cmd.chars() {
            match ch {
                '"' => in_quotes = !in_quotes,
                c if c.is_whitespace() && !in_quotes => {
                    if !cur.is_empty() {
                        parts.push(std::mem::take(&mut cur));
                    }
                }
                c => cur.push(c),
            }
        }
        if !cur.is_empty() {
            parts.push(cur);
        }
        parts
    }

    pub fn worker_loop(
        rx: mpsc::Receiver<WorkerMsg>,
        on_lighting_next: Arc<dyn Fn() + Send + Sync>,
        on_trigger: Arc<dyn Fn(&str) + Send + Sync>,
    ) {
        let mut cycle_snapshot: Vec<isize> = Vec::new();
        let mut cycle_cursor: usize = 0;
        let mut cycle_last = Instant::now() - Duration::from_secs(60);

        for msg in rx {
            let (action, phase) = match msg {
                WorkerMsg::Activity(trig) => {
                    on_trigger(&trig);
                    continue;
                }
                WorkerMsg::Action(a, p) => (a, p),
            };
            if let ActionConfig::Hotkey { ref keys, hold: true } = action {
                if let Ok(vks) = parse_hotkey_combo(keys) {
                    let inputs: Vec<INPUT> = match phase {
                        TriggerPhase::Down => vks.iter().map(|&vk| make_key_input(vk, false)).collect(),
                        TriggerPhase::Up => vks.iter().rev().map(|&vk| make_key_input(vk, true)).collect(),
                    };
                    send_inputs(&inputs);
                }
                continue;
            }

            if phase != TriggerPhase::Down {
                continue;
            }

            match action {
                ActionConfig::SwitchApp => send_key_combo(&[0x12, 0x09]), // Native Alt+Tab
                ActionConfig::AppSwitcher => send_key_combo(&[0x11, 0x12, 0x09]), // Native Ctrl+Alt+Tab
                ActionConfig::CycleApps { direction } => {
                    let step: isize = if matches!(
                        direction.to_ascii_lowercase().as_str(),
                        "prev" | "previous" | "back"
                    ) {
                        -1
                    } else {
                        1
                    };
                    let live: Vec<isize> = list_switchable_windows().into_iter().map(|(h, _)| h).collect();
                    if live.is_empty() {
                        cycle_snapshot.clear();
                        continue;
                    }
                    let same_set = cycle_snapshot.len() == live.len()
                        && cycle_snapshot.iter().all(|h| live.contains(h));
                    if cycle_snapshot.is_empty()
                        || cycle_last.elapsed() > CYCLE_SESSION_TIMEOUT
                        || !same_set
                    {
                        let fg = unsafe { GetForegroundWindow() as isize };
                        cycle_cursor = live.iter().position(|&h| h == fg).unwrap_or(0);
                        cycle_snapshot = live;
                    }
                    let len = cycle_snapshot.len() as isize;
                    cycle_cursor = ((cycle_cursor as isize + step).rem_euclid(len)) as usize;
                    cycle_last = Instant::now();
                    activate_window(cycle_snapshot[cycle_cursor]);
                }
                ActionConfig::TaskView => send_key_combo(&[0x5B, 0x09]),
                ActionConfig::DesktopPrev => send_key_combo(&[0x5B, 0x11, 0x25]),
                ActionConfig::DesktopNext => send_key_combo(&[0x5B, 0x11, 0x27]),
                ActionConfig::FocusApp { exe, launch } => {
                    let raw = exe.trim().to_ascii_lowercase();
                    let target = if raw.ends_with(".exe") {
                        raw
                    } else {
                        format!("{raw}.exe")
                    };
                    let matches: Vec<isize> = list_switchable_windows()
                        .into_iter()
                        .filter(|(_, e)| *e == target)
                        .map(|(h, _)| h)
                        .collect();
                    if !matches.is_empty() {
                        let fg = unsafe { GetForegroundWindow() as isize };
                        let next = matches
                            .iter()
                            .position(|&h| h == fg)
                            .map(|i| matches[(i + 1) % matches.len()])
                            .unwrap_or(matches[0]);
                        activate_window(next);
                    } else if let Some(cmd_str) = launch {
                        let parts = split_command_line(&cmd_str);
                        if let Some((prog, args)) = parts.split_first() {
                            let _ = Command::new(prog).args(args).spawn();
                        }
                    }
                }
                ActionConfig::Hotkey { keys, hold: false } => {
                    if let Ok(vks) = parse_hotkey_combo(&keys) {
                        send_key_combo(&vks);
                    }
                }
                ActionConfig::Media { command } => {
                    if let Some(vk) = media_vk(&command) {
                        send_key_combo(&[vk]);
                    }
                }
                ActionConfig::Mouse { command } => send_mouse_cmd(&command),
                ActionConfig::LightingNext => on_lighting_next(),
                ActionConfig::Hotkey { hold: true, .. } | ActionConfig::Passthrough => {}
            }
        }
    }

    fn resolve_active(state: &HookState, trigger: &str) -> Option<ActionConfig> {
        if !state.enabled.load(Ordering::Relaxed) {
            return None;
        }
        // Never block WH_MOUSE_LL if config is briefly being saved
        let cfg = state.config.try_read().ok()?;
        let exe = if cfg.per_app_bindings.is_empty() {
            None
        } else {
            let fg = unsafe { GetForegroundWindow() };
            get_exe_for_hwnd(fg)
        };
        resolve_binding_for_app(&cfg, trigger, exe.as_deref())
    }

    fn handle_trigger(
        state: &HookState,
        trigger: &str,
        is_down: bool,
        is_up: bool,
        is_keyboard: bool,
    ) -> bool {
        if is_up {
            if let Ok(mut map) = state.suppressed.lock() {
                if let Some((prev, _)) = map.remove(trigger) {
                    if matches!(prev, ActionConfig::Hotkey { hold: true, .. }) {
                        let _ = state.tx.send(WorkerMsg::Action(prev, TriggerPhase::Up));
                    }
                    return true;
                }
            }
            return false;
        }
        if is_down {
            if state.notify_ui.load(Ordering::Relaxed) {
                let _ = state.tx.send(WorkerMsg::Activity(trigger.to_string()));
            }
            if state.enabled.load(Ordering::Relaxed) {
                // Only keyboard keys produce OS key auto-repeat; never lock out mouse buttons if UP was missed
                if is_keyboard {
                    if let Ok(map) = state.suppressed.lock() {
                        if let Some((_, ts)) = map.get(trigger) {
                            if ts.elapsed() < KEY_REPEAT_STALE_TIMEOUT {
                                return true; // swallow OS key auto-repeat
                            }
                        }
                    }
                }
                if let Some(action) = resolve_active(state, trigger) {
                    if let Ok(mut map) = state.suppressed.lock() {
                        map.insert(trigger.to_string(), (action.clone(), Instant::now()));
                    }
                    let _ = state.tx.send(WorkerMsg::Action(action, TriggerPhase::Down));
                    return true;
                }
            }
        }
        false
    }

    unsafe extern "system" fn mouse_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
        // Fast-path: ignore WM_MOUSEMOVE, left/right clicks, and vertical scroll with zero overhead
        let msg = wparam as u32;
        if code < 0
            || !matches!(
                msg,
                WM_XBUTTONDOWN | WM_XBUTTONUP | WM_MBUTTONDOWN | WM_MBUTTONUP | WM_MOUSEHWHEEL
            )
        {
            return CallNextHookEx(std::ptr::null_mut(), code, wparam, lparam);
        }

        if let Some(state) = HOOK_STATE.get() {
            let info = &*(lparam as *const MSLLHOOKSTRUCT);
            if (info.flags & LLMHF_INJECTED) == 0 {
                if msg == WM_XBUTTONDOWN || msg == WM_XBUTTONUP {
                    let xbtn = ((info.mouseData >> 16) & 0xFFFF) as u16;
                    let trig = if xbtn == XBUTTON1 {
                        Some("xbutton1")
                    } else if xbtn == XBUTTON2 {
                        Some("xbutton2")
                    } else {
                        None
                    };
                    if let Some(t) = trig {
                        if handle_trigger(
                            state,
                            t,
                            msg == WM_XBUTTONDOWN,
                            msg == WM_XBUTTONUP,
                            false,
                        ) {
                            return 1;
                        }
                    }
                } else if msg == WM_MBUTTONDOWN || msg == WM_MBUTTONUP {
                    if handle_trigger(
                        state,
                        "middle",
                        msg == WM_MBUTTONDOWN,
                        msg == WM_MBUTTONUP,
                        false,
                    ) {
                        return 1;
                    }
                } else if msg == WM_MOUSEHWHEEL {
                    let delta = ((info.mouseData >> 16) & 0xFFFF) as i16;
                    if delta != 0 {
                        let trig = if delta > 0 { "hwheel_right" } else { "hwheel_left" };
                        if state.notify_ui.load(Ordering::Relaxed) {
                            let _ = state.tx.send(WorkerMsg::Activity(trig.to_string()));
                        }
                        if state.enabled.load(Ordering::Relaxed) {
                            if let Some(action) = resolve_active(state, trig) {
                                if let Ok(mut last) = state.last_hwheel.lock() {
                                    if last.elapsed() > HWHEEL_DEBOUNCE {
                                        *last = Instant::now();
                                        // Tilt wheel has no release event; fire hold hotkeys as taps
                                        let normalized = match action {
                                            ActionConfig::Hotkey { keys, hold: true } => {
                                                ActionConfig::Hotkey { keys, hold: false }
                                            }
                                            other => other,
                                        };
                                        let _ = state
                                            .tx
                                            .send(WorkerMsg::Action(normalized, TriggerPhase::Down));
                                    }
                                }
                                return 1; // always suppress raw hwheel when bound
                            }
                        }
                    }
                }
            }
        }
        CallNextHookEx(std::ptr::null_mut(), code, wparam, lparam)
    }

    unsafe extern "system" fn kbd_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
        if code >= 0 {
            if let Some(state) = HOOK_STATE.get() {
                let info = &*(lparam as *const KBDLLHOOKSTRUCT);
                if (info.flags & LLKHF_INJECTED) == 0 && (0x7C..=0x87).contains(&info.vkCode) {
                    let trig = format!("f{}", info.vkCode - 0x6F);
                    let msg = wparam as u32;
                    if handle_trigger(
                        state,
                        &trig,
                        msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN,
                        msg == WM_KEYUP || msg == WM_SYSKEYUP,
                        true,
                    ) {
                        return 1;
                    }
                }
            }
        }
        CallNextHookEx(std::ptr::null_mut(), code, wparam, lparam)
    }

    pub fn hook_loop(tid_out: Arc<AtomicU32>) {
        unsafe {
            let tid = GetCurrentThreadId();
            let mut dummy: MSG = zeroed();
            PeekMessageW(&mut dummy, std::ptr::null_mut(), 0, 0, PM_NOREMOVE);
            tid_out.store(tid, Ordering::SeqCst);

            let h_mouse = SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_proc), std::ptr::null_mut(), 0);
            let h_kbd = SetWindowsHookExW(WH_KEYBOARD_LL, Some(kbd_proc), std::ptr::null_mut(), 0);

            let mut msg: MSG = zeroed();
            while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }

            if !h_mouse.is_null() {
                UnhookWindowsHookEx(h_mouse);
            }
            if !h_kbd.is_null() {
                UnhookWindowsHookEx(h_kbd);
            }
        }
    }
}
