$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Project venv python not found: $python"
}

& $python -m pip install pyinstaller
& $python -m PyInstaller --noconfirm --clean monitor_desktop.spec

Write-Host ""
Write-Host "Build completed. Output:"
Write-Host (Join-Path $PSScriptRoot "dist\MonitorDesktop")
