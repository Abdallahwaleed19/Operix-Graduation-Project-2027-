# OptiWork Edge Agent

Factory-local Python agent that discovers IP/ONVIF/RTSP cameras on the factory LAN and communicates **outbound-only** with the Operix Backend over HTTPS/HTTP.

## Features
- Outbound-only heartbeat & command polling (`POST /api/v1/edge/agent/heartbeat`)
- Bounded offline metadata queue for transient backend disconnects
- WS-Discovery UDP multicast + bounded CIDR port 554 RTSP scan
- Explicit ARP/neighbor MAC resolution with `confirmed` / `inferred` / `unknown` confidence
- Credential-redacted logging and masked RTSP URL reporting

## Quick Start (Windows PowerShell)
```powershell
Copy-Item .env.example .env
# Fill EDGE_AGENT_ID and EDGE_AGENT_KEY generated from Operix Settings -> Cameras -> Edge Agents
.\start_agent.ps1
```
