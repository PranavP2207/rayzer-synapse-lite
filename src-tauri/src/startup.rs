//! Native Windows auto-start (HKCU Run + Task Scheduler elevated logon task)
//! and Administrator elevation helpers for working over elevated (UIPI) windows.

use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct ElevationStatus {
    pub is_elevated: bool,
    pub startup_enabled: bool,
    pub elevated_startup_enabled: bool,
}

#[cfg(windows)]
mod win {
    use std::ffi::OsStr;
    use std::fs;
    use std::os::windows::ffi::OsStrExt;
    use std::os::windows::process::CommandExt;
    use std::process::Command;
    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_SUCCESS, HANDLE};
    use windows_sys::Win32::Security::{
        GetTokenInformation, TokenElevation, TOKEN_ELEVATION, TOKEN_QUERY,
    };
    use windows_sys::Win32::System::Registry::{
        RegCloseKey, RegDeleteValueW, RegOpenKeyExW, RegQueryValueExW, RegSetValueExW,
        HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ,
    };
    use windows_sys::Win32::System::Threading::{GetCurrentProcess, OpenProcessToken};
    use windows_sys::Win32::UI::Shell::ShellExecuteW;
    use windows_sys::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;

    const RUN_KEY: &str = "Software\\Microsoft\\Windows\\CurrentVersion\\Run";
    const VALUE_NAME: &str = "RayzerSynapseLite";
    const TASK_NAME: &str = "RayzerSynapseLite";
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(Some(0)).collect()
    }

    fn xml_escape(s: &str) -> String {
        let mut out = String::with_capacity(s.len());
        for ch in s.chars() {
            match ch {
                '&' => out.push_str("&amp;"),
                '<' => out.push_str("&lt;"),
                '>' => out.push_str("&gt;"),
                '"' => out.push_str("&quot;"),
                '\'' => out.push_str("&apos;"),
                _ => out.push(ch),
            }
        }
        out
    }

    fn encode_utf16_le_bom(s: &str) -> Vec<u8> {
        let mut bytes = Vec::with_capacity(2 + s.len() * 2);
        bytes.push(0xFF);
        bytes.push(0xFE);
        for unit in s.encode_utf16() {
            bytes.extend_from_slice(&unit.to_le_bytes());
        }
        bytes
    }

    fn current_user_id() -> Option<String> {
        let user = std::env::var("USERNAME").ok()?;
        let user = user.trim();
        if user.is_empty() {
            return None;
        }
        if let Ok(domain) = std::env::var("USERDOMAIN") {
            let domain = domain.trim();
            if !domain.is_empty() {
                return Some(format!("{domain}\\{user}"));
            }
        }
        Some(user.to_string())
    }

    pub fn is_elevated() -> bool {
        unsafe {
            let mut token: HANDLE = std::ptr::null_mut();
            if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut token) == 0 {
                return false;
            }
            let mut elevation = TOKEN_ELEVATION { TokenIsElevated: 0 };
            let mut ret_len: u32 = 0;
            let ok = GetTokenInformation(
                token,
                TokenElevation,
                (&mut elevation as *mut TOKEN_ELEVATION).cast(),
                std::mem::size_of::<TOKEN_ELEVATION>() as u32,
                &mut ret_len,
            );
            CloseHandle(token);
            ok != 0 && elevation.TokenIsElevated != 0
        }
    }

    pub fn restart_as_admin() -> Result<(), String> {
        let exe = std::env::current_exe().map_err(|e| format!("current_exe failed: {e}"))?;
        let verb = to_wide("runas");
        let file = to_wide(&exe.to_string_lossy());
        let params = to_wide("--elevated-restart");
        let res = unsafe {
            ShellExecuteW(
                std::ptr::null_mut(),
                verb.as_ptr(),
                file.as_ptr(),
                params.as_ptr(),
                std::ptr::null(),
                SW_SHOWNORMAL,
            )
        };
        let code = res as usize;
        if code > 32 {
            Ok(())
        } else if code == 5 {
            Err("Administrator permission prompt was cancelled.".to_string())
        } else {
            Err(format!("Failed to request Administrator elevation (code {code})."))
        }
    }

    pub fn is_registry_startup_enabled() -> bool {
        let subkey = to_wide(RUN_KEY);
        let value = to_wide(VALUE_NAME);
        let mut hkey = std::ptr::null_mut();
        let rc = unsafe {
            RegOpenKeyExW(
                HKEY_CURRENT_USER,
                subkey.as_ptr(),
                0,
                KEY_QUERY_VALUE,
                &mut hkey,
            )
        };
        if rc != ERROR_SUCCESS {
            return false;
        }
        let mut size = 0u32;
        let q = unsafe {
            RegQueryValueExW(
                hkey,
                value.as_ptr(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                &mut size,
            )
        };
        unsafe { RegCloseKey(hkey) };
        q == ERROR_SUCCESS && size > 0
    }

    pub fn set_registry_startup(enable: bool) -> Result<bool, String> {
        let subkey = to_wide(RUN_KEY);
        let value = to_wide(VALUE_NAME);
        let mut hkey = std::ptr::null_mut();
        let rc = unsafe {
            RegOpenKeyExW(
                HKEY_CURRENT_USER,
                subkey.as_ptr(),
                0,
                KEY_SET_VALUE,
                &mut hkey,
            )
        };
        if rc != ERROR_SUCCESS {
            return Err(format!("Failed to open HKCU Run registry key (code {rc})"));
        }
        let res = if enable {
            let exe = std::env::current_exe().map_err(|e| e.to_string())?;
            let cmd = format!("\"{}\" --minimized", exe.display());
            let data = to_wide(&cmd);
            let wr = unsafe {
                RegSetValueExW(
                    hkey,
                    value.as_ptr(),
                    0,
                    REG_SZ,
                    data.as_ptr().cast(),
                    (data.len() * 2) as u32,
                )
            };
            if wr == ERROR_SUCCESS {
                Ok(true)
            } else {
                Err(format!("RegSetValueExW failed (code {wr})"))
            }
        } else {
            let _ = unsafe { RegDeleteValueW(hkey, value.as_ptr()) };
            Ok(false)
        };
        unsafe { RegCloseKey(hkey) };
        res
    }

    pub fn is_elevated_task_enabled() -> bool {
        Command::new("schtasks.exe")
            .args(["/Query", "/TN", TASK_NAME])
            .creation_flags(CREATE_NO_WINDOW)
            .output()
            .map(|o| o.status.success())
            .unwrap_or(false)
    }

    fn delete_elevated_task() -> Result<(), String> {
        if !is_elevated_task_enabled() {
            return Ok(());
        }
        if !is_elevated() {
            return Err(
                "Click 'Restart as Administrator' first to modify the elevated startup task."
                    .to_string(),
            );
        }
        let out = Command::new("schtasks.exe")
            .args(["/Delete", "/F", "/TN", TASK_NAME])
            .creation_flags(CREATE_NO_WINDOW)
            .output()
            .map_err(|e| format!("Failed to run schtasks.exe: {e}"))?;
        if out.status.success() {
            Ok(())
        } else {
            let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
            Err(if stderr.is_empty() {
                "Failed to remove elevated startup task.".to_string()
            } else {
                stderr
            })
        }
    }

    fn create_elevated_task() -> Result<(), String> {
        if !is_elevated() {
            return Err(
                "Click 'Restart as Administrator' first to enable UAC-free elevated startup."
                    .to_string(),
            );
        }
        let exe = std::env::current_exe().map_err(|e| e.to_string())?;
        let exe_xml = xml_escape(&exe.to_string_lossy());
        let (trigger_user_xml, principal_user_xml) = match current_user_id() {
            Some(uid) => {
                let escaped = xml_escape(&uid);
                (
                    format!("\n      <UserId>{escaped}</UserId>"),
                    format!("\n      <UserId>{escaped}</UserId>"),
                )
            }
            None => (String::new(), String::new()),
        };

        let xml = format!(
            "<?xml version=\"1.0\" encoding=\"UTF-16\"?>\r\n\
<Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">\r\n\
  <RegistrationInfo>\r\n\
    <Description>Start Rayzer Synapse Lite silently in the system tray with elevated privileges so button remapping works over Administrator windows.</Description>\r\n\
  </RegistrationInfo>\r\n\
  <Triggers>\r\n\
    <LogonTrigger>{trigger_user_xml}\r\n\
      <Enabled>true</Enabled>\r\n\
    </LogonTrigger>\r\n\
  </Triggers>\r\n\
  <Principals>\r\n\
    <Principal id=\"Author\">{principal_user_xml}\r\n\
      <LogonType>InteractiveToken</LogonType>\r\n\
      <RunLevel>HighestAvailable</RunLevel>\r\n\
    </Principal>\r\n\
  </Principals>\r\n\
  <Settings>\r\n\
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\r\n\
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\r\n\
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\r\n\
    <AllowHardTerminate>false</AllowHardTerminate>\r\n\
    <StartWhenAvailable>true</StartWhenAvailable>\r\n\
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>\r\n\
    <AllowStartOnDemand>true</AllowStartOnDemand>\r\n\
    <Enabled>true</Enabled>\r\n\
    <Hidden>false</Hidden>\r\n\
    <RunOnlyIfIdle>false</RunOnlyIfIdle>\r\n\
    <WakeToRun>false</WakeToRun>\r\n\
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\r\n\
    <Priority>7</Priority>\r\n\
  </Settings>\r\n\
  <Actions Context=\"Author\">\r\n\
    <Exec>\r\n\
      <Command>{exe_xml}</Command>\r\n\
      <Arguments>--minimized</Arguments>\r\n\
    </Exec>\r\n\
  </Actions>\r\n\
</Task>\r\n"
        );

        let xml_path = std::env::temp_dir().join(format!(
            "rayzer-synapse-lite-task-{}.xml",
            std::process::id()
        ));
        fs::write(&xml_path, encode_utf16_le_bom(&xml))
            .map_err(|e| format!("Failed to write task XML: {e}"))?;

        let out = Command::new("schtasks.exe")
            .args([
                "/Create",
                "/F",
                "/TN",
                TASK_NAME,
                "/XML",
                &xml_path.to_string_lossy(),
            ])
            .creation_flags(CREATE_NO_WINDOW)
            .output();

        let _ = fs::remove_file(&xml_path);

        let out = out.map_err(|e| format!("Failed to run schtasks.exe: {e}"))?;
        if out.status.success() {
            // Remove HKCU Run entry so Windows doesn't launch two copies on login
            let _ = set_registry_startup(false);
            Ok(())
        } else {
            let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
            let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
            let detail = if !stderr.is_empty() { stderr } else { stdout };
            Err(if detail.is_empty() {
                "Failed to register elevated startup task.".to_string()
            } else {
                detail
            })
        }
    }

    pub fn is_any_startup_enabled() -> bool {
        is_elevated_task_enabled() || is_registry_startup_enabled()
    }

    pub fn set_startup(enable: bool) -> Result<bool, String> {
        if enable {
            if is_elevated_task_enabled() {
                return Ok(true);
            }
            set_registry_startup(true)
        } else {
            delete_elevated_task()?;
            set_registry_startup(false)?;
            Ok(false)
        }
    }

    pub fn set_elevated_startup(enable: bool) -> Result<super::ElevationStatus, String> {
        if enable {
            create_elevated_task()?;
        } else {
            let was_task = is_elevated_task_enabled();
            delete_elevated_task()?;
            // Fall back to standard HKCU Run startup if elevated startup was previously active
            if was_task {
                let _ = set_registry_startup(true);
            }
        }
        Ok(super::get_elevation_status())
    }
}

pub fn is_elevated() -> bool {
    #[cfg(windows)]
    {
        win::is_elevated()
    }
    #[cfg(not(windows))]
    {
        false
    }
}

pub fn restart_as_admin() -> Result<(), String> {
    #[cfg(windows)]
    {
        win::restart_as_admin()
    }
    #[cfg(not(windows))]
    {
        Err("Administrator elevation is only supported on Windows.".to_string())
    }
}

pub fn is_startup_enabled() -> bool {
    #[cfg(windows)]
    {
        win::is_any_startup_enabled()
    }
    #[cfg(not(windows))]
    {
        false
    }
}

pub fn is_elevated_startup_enabled() -> bool {
    #[cfg(windows)]
    {
        win::is_elevated_task_enabled()
    }
    #[cfg(not(windows))]
    {
        false
    }
}

pub fn set_startup_enabled(enable: bool) -> Result<bool, String> {
    #[cfg(windows)]
    {
        win::set_startup(enable)
    }
    #[cfg(not(windows))]
    {
        let _ = enable;
        Ok(false)
    }
}

pub fn set_elevated_startup_enabled(enable: bool) -> Result<ElevationStatus, String> {
    #[cfg(windows)]
    {
        win::set_elevated_startup(enable)
    }
    #[cfg(not(windows))]
    {
        let _ = enable;
        Ok(get_elevation_status())
    }
}

pub fn get_elevation_status() -> ElevationStatus {
    ElevationStatus {
        is_elevated: is_elevated(),
        startup_enabled: is_startup_enabled(),
        elevated_startup_enabled: is_elevated_startup_enabled(),
    }
}
