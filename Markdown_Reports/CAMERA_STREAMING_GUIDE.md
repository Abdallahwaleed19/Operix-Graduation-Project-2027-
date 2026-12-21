# Operix Camera & WebRTC Streaming Guide

## Streaming Topology (Single-RTSP Architecture)

```mermaid
sequenceDiagram
    participant Cam as RTSP Camera (LAN)
    participant FFmpeg as Edge Agent FFmpeg
    participant MTX as MediaMTX (:8889 / :8189)
    participant API as FastAPI Backend
    participant Web as React WebRTCPlayer

    FFmpeg->>Cam: Pull RTSP stream (single connection)
    FFmpeg->>API: (via StreamManager token request)
    API-->>FFmpeg: Short-lived publish stream JWT
    FFmpeg->>MTX: HTTP POST WHIP SDP + H264 RTP
    MTX->>API: POST /api/v1/edge/streams/authorize
    API-->>MTX: 200 OK (verified factory_id/camera_id JWT)
    Note over FFmpeg: Simultaneously tees rawvideo to AI bounded queue (maxsize=4)
    Web->>API: GET /api/v1/devices/cameras/{id}/stream-info
    API-->>Web: Masked URL + WHEP URL + short-lived read token + ICE config
    Web->>MTX: HTTP POST WHEP SDP (Bearer stream_token)
    MTX->>API: POST /api/v1/edge/streams/authorize
    MTX-->>Web: Live WebRTC Video Track
```

---

## MediaMTX Configuration

- Development config: [`infra/mediamtx/mediamtx.yml`](infra/mediamtx/mediamtx.yml)
  - `authMethod: http` pointing at `http://127.0.0.1:8000/api/v1/edge/streams/authorize` (fixed from port `8001` in Stage 3)
  - `webrtcAllowOrigin: '*'` for local multi-port React dev testing
  - Path regex: `~^factory_[a-zA-Z0-9_-]+/cam_[a-zA-Z0-9_-]+$`
- Host config: [`infra/mediamtx/mediamtx_host.yml`](infra/mediamtx/mediamtx_host.yml)

---

## Security & Credential Protection

- **Masked Database URLs:** Backend `CameraResponse._mask_embedded_credentials` redacts `rtsp://user:pass@host` to `rtsp://***:***@host` across REST responses and `get_camera_stream_info()`.
- **Masked Update Guard (`Stage 5B`):** `DeviceService.update_camera()` (`backend/app/services/device_service.py`) and `EditCameraPage.jsx` prevent an unmodified masked `***:***@` string from overwriting real credentials stored in the database, and reject partial modifications containing literal `***:***` with HTTP `422`.
- **Stream Tokens:** `create_stream_token()` issues short-lived (`STREAM_TOKEN_TTL_SECONDS`, default `180s`) JWTs with explicit `token_type="stream"` claim; Stage 4.5A strictly rejects stream tokens if presented to regular user API routes (`decode_access_token()`).
- **Verified Live Pipeline Scope:** Dual-camera local FFmpeg + MediaMTX + WHEP + `EdgeAIWorker` integration passes cleanly in `EdgeAgent/tests/test_phase_4_3a_pipeline.py` (with loopback `NO_PROXY=127.0.0.1,localhost`). End-to-end streaming from physical LAN IP cameras over remote VPS MediaMTX + TURN was not executed in this isolated workspace.
