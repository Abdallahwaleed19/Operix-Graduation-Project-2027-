# Operix Local MediaMTX Setup (Phase A)

- **Pinned Version:** MediaMTX `v1.9.3` (stored in `infra/mediamtx/bin/`, git-ignored).
- **Local Listeners:**
  - `127.0.0.1:8889` (TCP) — WebRTC WHIP/WHEP HTTP signaling (localhost-only).
  - `:8189` (UDP) — WebRTC ICE/RTP media transport.

## Required Windows Firewall Rules (Local / LAN Testing)
If testing from another device on the LAN (not needed for `127.0.0.1` loopback), allow inbound UDP `8189`:
```powershell
New-NetFirewallRule -DisplayName "Operix MediaMTX WebRTC UDP" -Direction Inbound -Protocol UDP -LocalPort 8189 -Action Allow
```
Do **not** open RTSP port `554` or MediaMTX `8889` to the public internet.

## Start Locally
```powershell
.\infra\mediamtx\bin\mediamtx.exe .\infra\mediamtx\mediamtx.yml
```
