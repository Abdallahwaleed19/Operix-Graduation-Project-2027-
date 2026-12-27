# =============================================================================
# Operix Edge Agent — Uninstall Silent Auto-Start Background Service
# =============================================================================
$TaskName = "OperixEdgeAgent"

$existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existingTask) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[OK] Removed Scheduled Task '$TaskName'."
}

$lnkPath = Join-Path ([Environment]::GetFolderPath("Startup")) "$TaskName.lnk"
if (Test-Path $lnkPath) {
    Remove-Item $lnkPath -Force
    Write-Host "[OK] Removed Startup shortcut '$lnkPath'."
}

Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*run_background.pyw*" -or $_.CommandLine -like "*EdgeAgent.app.main*" } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "[OK] Stopped background Edge Agent process PID $($_.ProcessId)."
    }
