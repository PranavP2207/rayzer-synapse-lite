@echo off
setlocal
set "APP_DIR=%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT=%STARTUP%\RayzerSynapseLite.lnk"

if /I "%~1"=="uninstall" (
    if exist "%SHORTCUT%" del "%SHORTCUT%"
    echo Removed Rayzer Synapse Lite from Windows Startup.
    exit /b 0
)

set "PYTHONW="
for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do (
    echo %%P | findstr /I /C:"\WindowsApps\" >nul
    if errorlevel 1 (
        set "PYTHONW=%%P"
        goto :found
    )
)

echo ERROR: Real pythonw.exe not found in PATH (skipped Windows Store stub).
echo Install Python 3 from https://www.python.org/downloads/ and check "Add Python to PATH".
exit /b 1

:found
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -COM WScript.Shell).CreateShortcut($env:SHORTCUT);" ^
  "$s.TargetPath=$env:PYTHONW;" ^
  "$s.Arguments='\"' + $env:APP_DIR + 'razer_lite.pyw\"';" ^
  "$s.WorkingDirectory=$env:APP_DIR;" ^
  "$s.Description='Rayzer Synapse Lite (No Synapse)';" ^
  "$s.Save()"

if errorlevel 1 (
    echo ERROR: Failed to create startup shortcut.
    exit /b 1
)

echo Installed startup shortcut: %SHORTCUT%
echo To remove it later, run: install_startup.bat uninstall
