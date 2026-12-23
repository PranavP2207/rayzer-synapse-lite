# Build Rayzer Synapse Lite (Rust + Tauri v2) on Windows
$ErrorActionPreference = "Stop"

Write-Host "==> Running razer-core unit tests..." -ForegroundColor Green
cargo test -p razer-core

if (-not (Get-Command cargo-tauri -ErrorAction SilentlyContinue)) {
    Write-Host "==> Installing tauri-cli v2..." -ForegroundColor Yellow
    cargo install tauri-cli --version "^2" --locked
}

Write-Host "==> Building Windows release binary & installer (.exe / .msi)..." -ForegroundColor Green
Push-Location src-tauri
try {
    cargo tauri build
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Build complete! Output artifacts:" -ForegroundColor Green
Write-Host "  Portable EXE: target\release\rayzer-synapse-lite.exe"
Write-Host "  Installers:   target\release\bundle\nsis\  and  target\release\bundle\msi\"
