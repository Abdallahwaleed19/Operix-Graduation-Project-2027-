# Operix — Public MediaMTX & Remote WebRTC Streaming Guide

## 1. Architecture Overview

```text
Factory IP Camera (RTSP on LAN)
  └─> Local Edge Agent (FFmpeg WHIP over HTTPS)
        └─> Public MediaMTX v1.9.3 Server (HTTPS :443 -> 127.0.0.1:8889 + UDP :8189)
              ├─ Auth Webhook ──> Operix FastAPI Backend (Hugging Face Spaces)
              └─ WHEP over HTTPS + UDP/TURN ICE ──> React Frontend (Vercel)
```

- **Signaling (HTTP/HTTPS):** `POST /{path}/whip` (Edge Agent publish) and `POST /{path}/whep` (Browser playback).
- **Media (UDP/ICE):** WebRTC RTP/SRTP media flows directly between peers and MediaMTX over UDP `8189` (or via a `coturn` TURN relay when behind symmetric NAT/firewalls).
- **Authorization:** Every `publish` and `read` request triggers MediaMTX `authHTTPAddress` -> `POST /api/v1/edge/streams/authorize` with short-lived scoped JWTs (`STREAM_TOKEN_TTL_SECONDS=180`).

---

## 2. Temporary Cloudflare Tunnel Setup & Feasibility Assessment

### 2.1 Why Cloudflare Tunnel Alone Cannot Carry WebRTC Video
- `cloudflared` proxies **HTTP/HTTPS/TCP** traffic to `127.0.0.1:8889` (WHIP & WHEP signaling).
- `cloudflared` **does not proxy arbitrary UDP media ports** (MediaMTX `webrtcLocalUDPAddress: :8189`).
- **Result:**
  - HTTPS WHIP/WHEP signaling (`201 Created` + SDP exchange) will succeed over Cloudflare Tunnel.
  - **Video frames will fail to arrive** if MediaMTX is behind CGNAT/NAT without public UDP reachability, because browsers and Edge Agents cannot reach `:8189/udp` through the tunnel.
  - Temporary Cloudflare Tunnel works **only** if one of the following holds:
    1. The MediaMTX host has a public IP (or router UDP `8189` port-forwarded) **and** `webrtcAdditionalHosts` is set to that public IP, **or**
    2. A public **TURN server (`coturn`)** relays media between Edge Agent / Browser and MediaMTX.
- **Recommendation:** Use Cloudflare Tunnel only for quick signaling checks; deploy MediaMTX + Caddy + `coturn` on a **public Linux VPS** for real remote WebRTC streaming.

### 2.2 Temporary `cloudflared` Configuration (Testing Only)
1. Start local MediaMTX bound to `127.0.0.1:8889` (never expose `554`, `9997`, or FastAPI admin APIs).
2. Update `webrtcAllowOrigin` in your local test config to match your Vercel origin (`https://operix-graduation-project-2027.vercel.app`), and set `authHTTPAddress` to your reachable backend (`/api/v1/edge/streams/authorize`).
3. Run a quick tunnel (or named tunnel) forwarding **only** `http://127.0.0.1:8889`:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8889
   ```
   Or with a named tunnel (`~/.cloudflared/config.yml`):
   ```yaml
   tunnel: <TUNNEL_UUID>
   credentials-file: /path/to/<TUNNEL_UUID>.json
   ingress:
     - hostname: stream-test.<YOUR_DOMAIN>
       service: http://127.0.0.1:8889
     - service: http_status:404
   ```
4. Never commit tunnel credentials (`*.json`) or tunnel URLs into source control.

---

## 3. Permanent VPS Deployment Architecture

Deploy on a single Ubuntu 22.04/24.04 VPS with a static public IPv4:
1. **MediaMTX v1.9.3** using `infra/mediamtx/mediamtx.vps.yml` (listens on `127.0.0.1:8889` for HTTP signaling and `0.0.0.0:8189/udp` for WebRTC ICE/RTP).
2. **Caddy (or Nginx)** terminating HTTPS on `:443` for `stream.<YOUR_DOMAIN>` and reverse-proxying to `127.0.0.1:8889`:
   ```caddyfile
   stream.<YOUR_DOMAIN> {
       reverse_proxy 127.0.0.1:8889
   }
   ```
   *(Caddy automatically handles Let's Encrypt TLS certificates and preserves `Authorization`, `Content-Type: application/sdp`, and `Location` headers.)*
3. **coturn (STUN/TURN)** on the same VPS (or dedicated relay) for restrictive NAT/corporate/mobile networks:
   - Listening ports: `3478/udp`, `3478/tcp`, `5349/tcp` (TLS optional), and relay range `49152-65535/udp`.
   - `/etc/turnserver.conf` essentials:
     ```ini
     listening-port=3478
     fingerprint
     lt-cred-mech
     realm=stream.<YOUR_DOMAIN>
     user=<TURN_USERNAME>:<TURN_CREDENTIAL>
     min-port=49152
     max-port=65535
     no-loopback-peers
     no-multicast-peers
     ```

---

## 4. DNS & Firewall Requirements

### DNS
- `A` record: `stream.<YOUR_DOMAIN>` → `<VPS_PUBLIC_IP>` (**DNS only / grey-clouded** if using Cloudflare DNS, so UDP `8189` and TURN `3478` are not proxied/dropped).

### VPS Firewall (`ufw` / Cloud Security Group)
| Port / Range | Protocol | Direction | Purpose |
|---|---|---|---|
| `443` | TCP | Inbound | HTTPS WHIP/WHEP signaling via Caddy/Nginx |
| `80` | TCP | Inbound | ACME HTTP-01 TLS cert renewal (redirect to 443) |
| `8189` | UDP | Inbound | MediaMTX WebRTC ICE / SRTP media |
| `3478` | TCP + UDP | Inbound | STUN / TURN signaling & relay control |
| `5349` | TCP | Inbound | Optional TURNS (TURN over TLS) |
| `49152-65535` | UDP | Inbound | TURN media relay ephemeral ports |
| `22` | TCP | Inbound | SSH (restrict to admin IP) |

**Do NOT open publicly:**
- `554/tcp` (RTSP stays strictly inside the factory LAN between IP camera and Edge Agent)
- `8889/tcp` (bound to `127.0.0.1`, reached only through HTTPS `:443` reverse proxy)
- `9997` / `9998` / `6060` (MediaMTX API/metrics/pprof disabled)

---

## 5. Hugging Face Spaces & Vercel Environment Variables

### Hugging Face Spaces Backend (`Abdallah20/operix-backend`)
Set under Space **Settings → Variables and secrets** (never commit secret values):
- `MEDIAMTX_PUBLIC_URL=https://stream.<YOUR_DOMAIN>`
- `MEDIAMTX_WHIP_BASE_URL=https://stream.<YOUR_DOMAIN>`
- `WEBRTC_STUN_URL=stun:stun.l.google.com:19302` (or `stun:stream.<YOUR_DOMAIN>:3478`)
- `WEBRTC_TURN_URL=turn:stream.<YOUR_DOMAIN>:3478`
- `WEBRTC_TURN_USERNAME=<TURN_USERNAME>`
- `WEBRTC_TURN_CREDENTIAL=<TURN_CREDENTIAL>`
- `ALLOWED_ORIGINS=https://operix-graduation-project-2027.vercel.app`

### Vercel Frontend
- `VITE_API_BASE_URL=https://abdallah20-operix-backend.hf.space`
- `VITE_WS_URL=wss://abdallah20-operix-backend.hf.space`
- `VITE_USE_MOCK_DATA=false`
*(No MediaMTX URL is hardcoded in Frontend; `WebRTCPlayer.jsx` reads `whep_url`, `stream_token`, and `ice_servers` dynamically from `/api/v1/devices/cameras/{id}/stream-info`.)*

---

## 6. Edge Agent Remote Connectivity

On the factory PC (`EdgeAgent/.env`):
- `OPERIX_BACKEND_URL=https://abdallah20-operix-backend.hf.space`
- `EDGE_AGENT_ID=<UUID>`
- `EDGE_AGENT_KEY=<SECRET_KEY>`
- Outbound HTTPS (`443/tcp`) to `abdallah20-operix-backend.hf.space` and `stream.<YOUR_DOMAIN>`
- Outbound UDP (`8189/udp`, `3478/udp`, `49152-65535/udp`) for WebRTC media & TURN fallback.
- No inbound ports required on the factory network.

---

## 7. Rollback Procedure

1. Disable affected cameras in Operix Settings (`is_active=false`) or stop `mediamtx` on the VPS (`systemctl stop mediamtx`).
2. Revert Fly.io secrets (`MEDIAMTX_PUBLIC_URL`, `MEDIAMTX_WHIP_BASE_URL`, `WEBRTC_TURN_*`) if switching back to local dev.
3. Edge Agent automatically stops FFmpeg WHIP publishers on the next heartbeat when `desired_streams` returns empty.

---

## 8. Two-Network Verification Checklist

1. **Network A (Factory LAN):** Connect IP camera (or local RTSP stream) + Edge Agent (`.\start_agent.ps1`). Confirm `/api/v1/edge/agent/streams/desired` returns `https://stream.<YOUR_DOMAIN>/factory_<id>/cam_<id>/whip`.
2. **Backend Auth Check:** Confirm MediaMTX logs show `200 OK` from `/api/v1/edge/streams/authorize` for `publish` and `401` for invalid/expired tokens or wrong factory paths.
3. **Network B (External Browser / Mobile Hotspot):** Log into Vercel frontend, open **Live Monitoring**, and verify:
   - `/api/v1/devices/cameras/{id}/stream-info` returns `whep_url` (`https://stream.<YOUR_DOMAIN>/...`), `stream_token`, and `ice_servers` (STUN + TURN).
   - `POST {whep_url}` returns `201 Created` with SDP answer.
   - Browser `chrome://webrtc-internals` shows `iceConnectionState: connected` and non-zero `bytesReceived` / `framesDecoded`.
   - Video frames render smoothly in `<video>` element.
4. **Resilience & Security:**
   - Unplug/stop camera RTSP → Edge Agent logs reconnect backoff and resumes video automatically when camera returns.
   - Attempt `POST /{path}/whep` with invalid token or token from another factory → MediaMTX returns `401 Unauthorized`.
