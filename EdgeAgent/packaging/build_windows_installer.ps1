<#
.SYNOPSIS
  Builds the Operix EdgeAgent 1-Click Windows Executable & Inno Setup Installer (.exe).
.DESCRIPTION
  1. Uses PyInstaller with EdgeAgent/packaging/operix_edge.spec to produce dist/OperixEdgeAgent/OperixEdgeAgent.exe.
  2. If Inno Setup (ISCC.exe) is installed, builds dist/installer/OperixEdgeAgent_Setup_1.0.0.exe.
#>
param(
    [string]$PythonExe = ".\backend\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Push-Location $RepoRoot

try {
    Write-Host "[1/3] Checking PyInstaller in $PythonExe ..." -ForegroundColor Cyan
    & $PythonExe -m PyInstaller --version | Out-Null

    Write-Host "[2/3] Building OperixEdgeAgent binary ..." -ForegroundColor Cyan
    & $PythonExe -m PyInstaller "EdgeAgent\packaging\operix_edge.spec" --clean --noconfirm

    $iscc = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if (-not $iscc -and (Test-Path "C:\Program Files (x86)\Inno Setup 6\ISCC.exe")) {
        $iscc = Get-Item "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    }

    if ($iscc) {
        Write-Host "[3/3] Compiling Windows Installer (.exe) via Inno Setup ..." -ForegroundColor Cyan
        & $iscc.Source "EdgeAgent\packaging\operix_edge_installer.iss"
        Write-Host "DONE! Installer ready in dist\installer\" -ForegroundColor Green
    } else {
        Write-Host "[3/3] PyInstaller bundle ready in dist\OperixEdgeAgent\." -ForegroundColor Green
        Write-Host "Install Inno Setup 6 (ISCC.exe) to also emit OperixEdgeAgent_Setup_1.0.0.exe." -ForegroundColor Yellow
    }
} finally {
    Pop-Location
}
