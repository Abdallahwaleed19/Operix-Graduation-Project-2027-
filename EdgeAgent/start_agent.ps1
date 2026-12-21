$ErrorActionPreference = "Stop"
$EdgeAgentDir = $PSScriptRoot
$RepoRoot = (Resolve-Path (Join-Path $EdgeAgentDir "..")).Path
$EnvFile = Join-Path $EdgeAgentDir ".env"
if (-not (Test-Path $EnvFile)) {
    $EnvFile = Join-Path $RepoRoot ".env"
}
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        if ($_ -match "^\s*([^#][^=]+)=(.*)$") {
            [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
        }
    }
}
$env:PYTHONPATH = $RepoRoot
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCmd) {
    $pythonExe = $pythonCmd.Source
} else {
    $pythonExe = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $pythonExe) {
    throw "Python executable not found in PATH or $env:LOCALAPPDATA\Programs\Python."
}
& $pythonExe -m EdgeAgent.app.main
