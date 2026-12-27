# =============================================================================
# Operix Edge Agent — Background Service Status & Recent Log Viewer
# =============================================================================
$TaskName = "OperixEdgeAgent"
$LogFile = Join-Path $PSScriptRoot ".edge_agent.log"

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) {
    Write-Host "Scheduled Task : $TaskName (State: $($task.State))"
} else {
    Write-Host "Scheduled Task : Not installed"
}

$procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*run_background.pyw*" -or $_.CommandLine -like "*EdgeAgent.app.main*" }
if ($procs) {
    foreach ($p in $procs) {
        Write-Host "Process Active : PID $($p.ProcessId) ($($p.Name))"
    }
} else {
    Write-Host "Process Active : NOT RUNNING"
}

if (Test-Path $LogFile) {
    Write-Host "`n--- Last 25 log lines ($LogFile) ---"
    Get-Content $LogFile -Tail 25
} else {
    Write-Host "`nNo log file yet at $LogFile"
}
