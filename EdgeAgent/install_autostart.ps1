# =============================================================================
# Operix Edge Agent — Silent Windows Auto-Start Installer (Zero-Touch Cameras)
# Installs a per-user Windows Scheduled Task (plus Startup shortcut fallback)
# so Operix Edge Agent starts silently on Windows logon, runs on battery,
# auto-restarts on failure, and automatically streams cameras on power-up.
# =============================================================================
$ErrorActionPreference = "Stop"

$TaskName = "OperixEdgeAgent"
$EdgeAgentDir = $PSScriptRoot
$RepoRoot = (Resolve-Path (Join-Path $EdgeAgentDir "..")).Path
$LauncherPyw = Join-Path $EdgeAgentDir "run_background.pyw"

$edgePythonw = Join-Path $EdgeAgentDir ".venv\Scripts\pythonw.exe"
$backendPythonw = Join-Path $RepoRoot "backend\.venv\Scripts\pythonw.exe"
if (Test-Path $edgePythonw) {
    $pythonwExe = $edgePythonw
} elseif (Test-Path $backendPythonw) {
    $pythonwExe = $backendPythonw
} else {
    $cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($cmd) {
        $pythonwExe = $cmd.Source
    } else {
        throw "pythonw.exe not found in EdgeAgent\.venv, backend\.venv, or PATH."
    }
}

# Stop any running previous instance cleanly before re-registering
$existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existingTask) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object {
        $_.CommandLine -like "*run_background.pyw*" -or
        $_.CommandLine -like "*EdgeAgent.app.main*" -or
        ($_.Name -eq "ffmpeg.exe" -and $_.CommandLine -like "*-f whip*")
    } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$action = New-ScheduledTaskAction `
    -Execute $pythonwExe `
    -Argument ('"' + $LauncherPyw + '"') `
    -WorkingDirectory $RepoRoot

$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew `
    -Hidden

$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $action `
        -Trigger $trigger `
        -Settings $settings `
        -Principal $principal `
        -Description "Operix Edge Agent silent background daemon for automatic IP camera streaming and GPU AI detection." `
        -Force | Out-Null

    Start-ScheduledTask -TaskName $TaskName
    Start-Sleep -Seconds 2
    $info = Get-ScheduledTask -TaskName $TaskName
    Write-Host "[OK] Registered & started Windows Scheduled Task '$TaskName' (State=$($info.State))."
} catch {
    Write-Warning "Task Scheduler registration failed ($($_.Exception.Message)); installing Startup folder shortcut fallback..."
    $startupDir = [Environment]::GetFolderPath("Startup")
    $lnkPath = Join-Path $startupDir "$TaskName.lnk"
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($lnkPath)
    $sc.TargetPath = $pythonwExe
    $sc.Arguments = '"' + $LauncherPyw + '"'
    $sc.WorkingDirectory = $RepoRoot
    $sc.WindowStyle = 7
    $sc.Description = "Operix Edge Agent background service"
    $sc.Save()
    Start-Process -FilePath $pythonwExe -ArgumentList ('"' + $LauncherPyw + '"') -WorkingDirectory $RepoRoot -WindowStyle Hidden
    Write-Host "[OK] Installed Startup shortcut '$lnkPath' and started Edge Agent silently."
}
