//! Native Windows auto-start via HKCU\Software\Microsoft\Windows\CurrentVersion\Run.

#[cfg(windows)]
mod win {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Foundation::ERROR_SUCCESS;
    use windows_sys::Win32::System::Registry::{
        RegCloseKey, RegDeleteValueW, RegOpenKeyExW, RegQueryValueExW, RegSetValueExW,
        HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ,
    };

    const RUN_KEY: &str = "Software\\Microsoft\\Windows\\CurrentVersion\\Run";
    const VALUE_NAME: &str = "RayzerSynapseLite";

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(Some(0)).collect()
    }

    pub fn is_enabled() -> bool {
        let subkey = to_wide(RUN_KEY);
        let value = to_wide(VALUE_NAME);
        let mut hkey = std::ptr::null_mut();
        let rc = unsafe { RegOpenKeyExW(HKEY_CURRENT_USER, subkey.as_ptr(), 0, KEY_QUERY_VALUE, &mut hkey) };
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

    pub fn set_enabled(enable: bool) -> Result<bool, String> {
        let subkey = to_wide(RUN_KEY);
        let value = to_wide(VALUE_NAME);
        let mut hkey = std::ptr::null_mut();
        let rc = unsafe { RegOpenKeyExW(HKEY_CURRENT_USER, subkey.as_ptr(), 0, KEY_SET_VALUE, &mut hkey) };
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
}

pub fn is_startup_enabled() -> bool {
    #[cfg(windows)]
    {
        win::is_enabled()
    }
    #[cfg(not(windows))]
    {
        false
    }
}

pub fn set_startup_enabled(enable: bool) -> Result<bool, String> {
    #[cfg(windows)]
    {
        win::set_enabled(enable)
    }
    #[cfg(not(windows))]
    {
        let _ = enable;
        Ok(false)
    }
}
