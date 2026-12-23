//! Pure-Rust core for Rayzer Synapse Lite (zero external dependencies).
//!
//! Contains:
//! - `protocol`: Razer Protocol 2.5 packet framing (91B & 65B HID Feature Reports),
//!   CRC verification, and Extended Chroma / Classic LED effect builders.
//! - `keycodes`: Win32 virtual-key code table, hotkey combo parser, and extended-key flags.

pub mod keycodes;
pub mod protocol;
