# Operix EdgeAgent — Commercial Windows Packaging Guide

Operix EdgeAgent ships with a complete commercial packaging kit so any customer factory can install it in 1 click without setting up Python or virtual environments.

## Build Steps (Windows)

```powershell
# 1. Install PyInstaller once in the project venv
.\backend\.venv\Scripts\python.exe -m pip install pyinstaller

# 2. Build the standalone binary + Inno Setup (.exe) installer
.\EdgeAgent\packaging\build_windows_installer.ps1
```

## Outputs
- **Standalone Bundle:** `dist\OperixEdgeAgent\OperixEdgeAgent.exe`
- **1-Click Windows Installer:** `dist\installer\OperixEdgeAgent_Setup_1.0.0.exe` (registers automatic Windows startup via Task Scheduler and launches the zero-config Auto-Pairing wizard).

## Production Environment Variables
- `OPERIX_BACKEND_URL` — Central Operix API URL (e.g. `https://abdallah20-operix-backend.hf.space`)
- `AI_DEVICE` — `0` (NVIDIA CUDA GPU, e.g., Quadro P620) or `cpu`
- `EDGE_OTA_SYNC_INTERVAL_S` — Model OTA polling interval (default `30` seconds)
