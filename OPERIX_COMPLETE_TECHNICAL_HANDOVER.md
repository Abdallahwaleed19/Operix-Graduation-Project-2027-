# OPERIX — Complete Technical Handover, Reverse Engineering & Audit Report

**Audit Date:** 2026-12-13  
**Repository:** `Operix-Graduation-Project-2027-` (`Abdallahwaleed19/Operix-Graduation-Project-2027-`)  
**Audited Branch / HEAD:** `main` @ `218d822` (`fix(frontend): enable live WebRTC stream on Dashboard camera cards`)  
**Audit Scope:** Strictly read-only inspection and documentation. Zero source code, database, migration, secret, or deployment changes were performed.

---

## 1. Executive Summary

**Operix** is a multi-tenant Industrial AI Safety Platform designed around factory-scoped isolation (`factory_id`), real-time IP camera management via a Windows Edge Agent, WebRTC live video streaming, rule-based safety event evaluation, incident/evidence management, workforce analytics, and a bilingual (Arabic/English) Hybrid RAG AI Assistant.

### Current Readiness Snapshot
- **Core Backend (`backend/`):** FastAPI + SQLAlchemy 2.x + PostgreSQL (with SQLite test fallback) is substantially implemented across Auth/RBAC, Devices, Edge Discovery/Pairing, WebRTC Stream Authorization, Events, Rule Evaluation, Incidents, Workforce Analytics, Reports, Evidence, and Hybrid RAG Assistant.
- **Smart Camera & Edge Agent (`EdgeAgent/`):** Zero-config auto-pairing (`OPX-...`), ONVIF/WS-Discovery + TCP/554 + ARP MAC scanning, admin confirmation/rejection, and automatic RTSP-to-WHIP publishing (`StreamManager` + `WHIPCameraPublisher`) are implemented and merged into `main`.
- **WebRTC Live Streaming (`infra/mediamtx/`, `EdgeAgent/streaming/`, `Frontend/.../WebRTCPlayer.jsx`):** End-to-end `RTSP → Edge Agent (FFmpeg) → WHIP → MediaMTX → WHEP → React <video>` pipeline is implemented, locally verified (synthetic + browser), and hardware-tested against `192.168.1.8` with AWS EC2 MediaMTX + Caddy + Coturn (`13.61.7.51`, `39f431c`).
- **AI / Computer Vision (`AI/`, `member_1_person_tracking/`, `Computer Vision/member_2_fall_detection/`, `weights/`):** Real trained PPE weights (`weights/best_v2.pt`, ~19.2 MB) and standalone Ultralytics/ByteTrack/Pose CV modules exist, **but CV inference is NOT yet wired into `EdgeAgent/` or `backend/app/`**.
- **AI Assistant & RAG (`HybridRAGService`, `backend/ai-services/llm_rag_assistant/`):** Hybrid SQL + vector retrieval with `openai` / `groq` / `ollama` / `mock` providers and deterministic database fallback (`deterministic-rag-v2`) is operational. However, no backend endpoint populates `ai_documents`/`ai_document_chunks` (`pgvector` table), leaving the `NumPyVectorStore` ingestion pipeline disconnected from the production `HybridRAGService` path.
- **Incident & Evidence Coupling:** `EventService.ingest_event` evaluates `SafetyRule`s and broadcasts over WebSocket, **but does not automatically create `Incident` rows or capture `EvidenceFile` snapshots**.
- **Database Migrations:** Alembic `0001`–`0003` cover `cameras` discovery columns, `edge_*` tables, and `FORCE ROW LEVEL SECURITY`, **but no Alembic migration exists in `backend/migrations/versions/` for Core MVP tables (`tenant.py`, `operational.py`, `incidents.py`) or AI tables (`ai.py`)**. Live Neon PostgreSQL schema was **NOT VERIFIED** (per safety restrictions).

---

## 2. Repository & Git Status

### Branch & Working Tree State
- **Current Branch:** `main` (tracks `origin/main`, up to date)
- **Latest Commit (`HEAD`):** `218d822` (`fix(frontend): enable live WebRTC stream on Dashboard camera cards`)
- **Working Tree:** `nothing to commit, working tree clean`
- **Local Branches:** `main`, `feature/operix-smart-camera-ai`, `feature/operix-webrtc-live-streaming`
- **Remote Branches:** `origin/main`, `origin/feature/operix-webrtc-live-streaming`, `origin/member1/person-tracking`

### Key Feature & Merge Lineage
| Feature / Milestone | Branch | Key Commits | Merged into `main`? |
|---|---|---|---|
| Smart Camera Discovery + RLS + Security | `feature/operix-smart-camera-ai` | `12bd999`, `33cdae7`, `0185807`, `6303879`, `b1324ef` | Yes (`e37dc09`) |
| Person Tracking (ByteTrack + Zone Debouncer) | `member1/person-tracking` | `847db51` | Yes (PR #3, `aff9aa9`) |
| Admin-only Edge/Discovery Delete + Auto-Pairing (`OPX-...`) | `main` | `221bd02`, `26e2d2a` | Yes (direct on `main`) |
| WebRTC Local MediaMTX + FFmpeg WHIP Publisher (Phase A+B) | `feature/operix-webrtc-live-streaming` | `29c877a` | Yes (PR #4, `69c803b`) |
| Automatic WHIP, MediaMTX Auth Webhook & React WHEP Player (Phase C–E) | `feature/operix-webrtc-live-streaming` | `bd91b83`, `1677f9a` | Yes (PR #4, `69c803b`) |
| FastAPI `<0.136.0` Pin for CI Compatibility | `feature/operix-webrtc-live-streaming` | `12384ed` | Yes (PR #4, `69c803b`) |
| VPS MediaMTX Config (`mediamtx.vps.yml`), Deployment Guide, `start_agent.ps1` | `feature/operix-webrtc-live-streaming` | `39f431c` | Yes (PR #4, `69c803b`) |
| WHIP WAN UDP `-ts_buffer_size` + Transcode Bitrate Cap | `main` | `aa359f9` | Yes (direct on `main`) |
| Dashboard (`FactoryOverviewPage`) WebRTC Stream Activation | `main` | `218d822` | Yes (direct on `main`) |

---

## 3. Complete Project Structure

| Directory | Purpose | Status |
|---|---|---|
| `backend/` | FastAPI backend, SQLAlchemy ORM, Alembic migrations, services, pytest suite, `Dockerfile`, `fly.toml` | Active / Deployed (`operix-backend.fly.dev`) |
| `backend/ai-services/` | Modular AI packages: `llm_rag_assistant/`, `workforce_analytics/`, `incident_evidence/`, `phase1_adapter.py` | Active (wired via `ai_deps.py`) |
| `Frontend/` | React 18 + Vite 6 SPA, contexts, API/WS services, `WebRTCPlayer`, pages, `vercel.json` | Active / Deployed (`Vercel`) |
| `EdgeAgent/` | Windows Python agent: pairing, heartbeat, ONVIF/TCP554/ARP discovery, `StreamManager`, `WHIPCameraPublisher` | Active (runs on factory LAN PC) |
| `infra/mediamtx/` | MediaMTX `v1.9.3` configs (`mediamtx.yml`, `mediamtx.vps.yml`), firewall & remote deployment docs (`bin/` git-ignored) | Active (local + AWS EC2 `13.61.7.51`) |
| `AI/` | Generic CV inference engine (`UltralyticsProvider`, `MockSafetyProvider`, 5 adapters, `RTSPCameraWorker`, `SafetyEventProcessor`) | Standalone (unwired from Backend/EdgeAgent) |
| `member_1_person_tracking/` | ByteTrack + polygon zone debouncer (`PersonTrackingModule`, `yolo26n.pt` config) | Standalone (unwired) |
| `Computer Vision/member_2_fall_detection/` | Pose-based fall detection (`FallDetectionModule`, `yolo26n-pose.pt` + temporal rules, 11 test files) | Standalone (unwired) |
| `weights/` | Trained YOLO PPE checkpoint (`weights/best_v2.pt`, 19,199,066 bytes) | Present on disk |
| `.github/workflows/` | GitHub Actions CI/CD (`ci-cd.yml`: backend pytest, frontend vite build, optional Fly.io deploy) | Active |
| `colab/`, `configs/`, `DataBase/`, `Diagrams/`, `docs/`, `Operix UI/`, `Operix_Cam/`, `reports/`, `results/`, `review_delivery/`, `scripts/` | Supporting notebooks, legacy docs, UI prototypes, schemas, scripts | Reference / Historical |

---

## 4. Backend Architecture (`backend/`)

### Entry Point & Core (`backend/app/main.py`, `backend/app/core/*`)
- **`create_application()` (`app/main.py:100-145`)**: Configures `CORSMiddleware` (`allow_origins=settings.ALLOWED_ORIGINS`, `allow_credentials=True`), registers global exception handlers (`register_error_handlers`), mounts `health.router` and `websockets.router` at root `""`, mounts `api_router` at `/api/v1`, and exposes `GET /`.
- **`lifespan()` (`app/main.py:28-98`)**: Initializes logging, syncs AI storage env vars (`sync_ai_service_env()`), checks DB (`check_db_connection()`), connects `aioredis` (`app.state.redis`) failing closed if Redis is unreachable, and shuts down `ws_manager.close_all(timeout=10.0)` before closing Redis.
- **`Settings` (`app/core/config.py`)**: Pydantic `BaseSettings` reading `.env`; redacts `DATABASE_URL`, `REDIS_URL`, `WS_TICKET_KEY`, `SECRET_KEY` in `__repr__`. Requires `WS_TICKET_KEY` (`min_length=32`).
- **`database.py` & `db_target.py`**: Enforces `OPERIX_REJECT_PRODUCTION_DB=1` guard (`reject_operix_db()` blocks `operix_db`). `set_tenant_context()` sets PostgreSQL transaction-local GUCs `app.factory_id` and `app.user_id` (`SELECT set_config(..., true)`), failing closed (`TenantAccessDeniedException`) in non-debug mode if setting fails.
- **`security.py`**: Custom HS256 HMAC-SHA256 JWT (`create_access_token`, `decode_access_token`, `create_stream_token`, `verify_stream_token`), `bcrypt` password hashing (12 rounds), SHA-256 refresh token hashing, Redis-backed 1-time WS ticket (`WS_TICKET_KEY`, `<=30s` TTL, `jti` replay protection), constant-time `X-Camera-Key` check (`verify_cv_producer_key`).
- **`websocket.py` (`WebSocketConnectionManager`)**: Tracks WebSockets per `factory_id` under `asyncio.Lock` and manages graceful shutdown (`close_all`).
- **`errors.py`**: Uniform JSON error envelope (`status`, `error_code`, `message`, `details`, `timestamp`).

### Complete API Inventory

> All REST endpoints return `APIResponse[T]` (`status`, `data`, `meta`) unless noted. `health.router` and `websockets.router` are mounted both at root `""` and `/api/v1`.

| Method | Full Path(s) | Purpose | Auth / RBAC | Request Schema | Response Schema | Router File |
|---|---|---|---|---|---|---|
| GET | `/` | Root health/version info | None | — | `Dict[str, str]` | `main.py` |
| GET | `/health`, `/api/v1/health` | System, DB & AI health | None | — | `APIResponse[HealthData]` | `health.py` |
| GET | `/health/live`, `/api/v1/health/live` | Liveness probe | None | — | `{"status": "alive"}` | `health.py` |
| POST | `/api/v1/auth/login` | Email/password login + lockout | None | `LoginRequest` | `APIResponse[LoginData]` | `auth.py` |
| GET | `/api/v1/auth/me` | Current user context | `get_current_user_context` | — | `APIResponse[MeData]` | `auth.py` |
| POST | `/api/v1/auth/refresh` | Rotate refresh token | Refresh token | `RefreshRequest` | `APIResponse[LoginData]` | `auth.py` |
| POST | `/api/v1/auth/logout` | Revoke refresh token | Refresh token | `LogoutRequest` | `APIResponse[LogoutData]` | `auth.py` |
| POST | `/api/v1/auth/ws-ticket` | Issue 1-time Redis WS ticket | Bearer JWT + membership | `WsTicketRequest` | `APIResponse[WsTicketData]` | `auth.py` |
| POST | `/api/v1/auth/register` | Public self-registration (`INVITED`) | None | `RegisterRequest` | `APIResponse[RegisterData]` | `auth.py` |
| POST | `/api/v1/auth/forgot-password` | Send password reset email | None | `ForgotPasswordRequest` | `APIResponse[dict]` | `auth.py` |
| GET | `/api/v1/auth/validate-reset-token` | Validate password reset token | None | Query `token` | `APIResponse[dict]` | `auth.py` |
| POST | `/api/v1/auth/reset-password` | Reset password with token | Reset token | `ResetPasswordRequest` | `APIResponse[dict]` | `auth.py` |
| POST | `/api/v1/auth/accept-invite` | Activate invited user | Invite token | `AcceptInviteRequest` | `APIResponse[AcceptInviteData]` | `auth.py` |
| GET | `/api/v1/users` | List factory users | JWT + `_USER_READ_ROLES` | Query `limit`, `offset` | `APIResponse[FactoryUserListResponse]` | `users.py` |
| GET | `/api/v1/users/{user_id}` | Get factory user | JWT + `_USER_READ_ROLES` | — | `APIResponse[FactoryUserResponse]` | `users.py` |
| POST | `/api/v1/users/invite` | Invite user | JWT + `_USER_ADMIN_ROLES` | `UserInviteRequest` | `APIResponse[FactoryUserResponse]` | `users.py` |
| PATCH | `/api/v1/users/{user_id}` | Update user/role/status | JWT + `_USER_ADMIN_ROLES` | `UserUpdateRequest` | `APIResponse[FactoryUserResponse]` | `users.py` |
| DELETE | `/api/v1/users/{user_id}` | Remove user from factory | JWT + `_USER_ADMIN_ROLES` | — | `APIResponse[dict]` | `users.py` |
| GET | `/api/v1/roles` | List roles + permissions | JWT + `_ROLE_READ_ROLES` | — | `APIResponse[RoleListResponse]` | `roles.py` |
| GET | `/api/v1/roles/permissions` | List canonical permissions | JWT + `_ROLE_READ_ROLES` | — | `APIResponse[List[PermissionResponse]]` | `roles.py` |
| GET | `/api/v1/roles/{role_id}` | Get role details | JWT + `_ROLE_READ_ROLES` | — | `APIResponse[RoleResponse]` | `roles.py` |
| PATCH | `/api/v1/roles/memberships/{user_id}` | Assign membership role | JWT + `_ROLE_ADMIN_ROLES` | `MembershipRoleAssignRequest` | `APIResponse[FactoryUserResponse]` | `roles.py` |
| GET | `/api/v1/factories/current` | Get factory settings | `get_current_user_context` | — | `APIResponse[FactorySettingsResponse]` | `factories.py` |
| PATCH | `/api/v1/factories/current` | Update factory settings | JWT + `_FACTORY_ADMIN_ROLES` | `FactorySettingsUpdate` | `APIResponse[FactorySettingsResponse]` | `factories.py` |
| GET | `/api/v1/devices/cameras` | List cameras | `get_current_user_context` | Filters + pagination | `APIResponse[CameraListResponse]` | `devices.py` |
| GET | `/api/v1/devices/cameras/{camera_id}` | Get camera | `get_current_user_context` | — | `APIResponse[CameraResponse]` | `devices.py` |
| POST | `/api/v1/devices/cameras` | Register camera | JWT + `_DEVICE_ADMIN_ROLES` | `CameraCreate` | `APIResponse[CameraResponse]` | `devices.py` |
| PATCH | `/api/v1/devices/cameras/{camera_id}` | Update camera | JWT + `_DEVICE_ADMIN_ROLES` | `CameraUpdate` | `APIResponse[CameraResponse]` | `devices.py` |
| POST | `/api/v1/devices/cameras/{camera_id}/toggle` | Toggle camera active flag | JWT + `_DEVICE_ADMIN_ROLES` | — | `APIResponse[CameraResponse]` | `devices.py` |
| GET | `/api/v1/devices/cameras/{camera_id}/stream-info` | WHEP URL, read token & ICE | `get_current_user_context` | — | `APIResponse[CameraStreamInfoResponse]` | `devices.py` |
| POST | `/api/v1/devices/cameras/{camera_id}/test-connection` | TCP reachability test | JWT + `_DEVICE_ADMIN_ROLES` | — | `APIResponse[CameraConnectionTestResponse]` | `devices.py` |
| POST | `/api/v1/devices/cameras/{camera_id}/detections` | Ingest normalized detection | JWT + `_DEVICE_ADMIN_ROLES` | `CameraDetectionIngestRequest` | `APIResponse[CameraDetectionIngestResponse]` | `devices.py` |
| GET | `/api/v1/devices/sensors` | List sensors | `get_current_user_context` | Filters + pagination | `APIResponse[SensorListResponse]` | `devices.py` |
| GET | `/api/v1/devices/sensors/{sensor_id}` | Get sensor | `get_current_user_context` | — | `APIResponse[SensorResponse]` | `devices.py` |
| POST | `/api/v1/devices/sensors` | Register sensor | JWT + `_DEVICE_ADMIN_ROLES` | `SensorCreate` | `APIResponse[SensorResponse]` | `devices.py` |
| PATCH | `/api/v1/devices/sensors/{sensor_id}` | Update sensor | JWT + `_DEVICE_ADMIN_ROLES` | `SensorUpdate` | `APIResponse[SensorResponse]` | `devices.py` |
| POST | `/api/v1/devices/sensors/{sensor_id}/toggle` | Toggle sensor active flag | JWT + `_DEVICE_ADMIN_ROLES` | — | `APIResponse[SensorResponse]` | `devices.py` |
| GET | `/api/v1/devices/sensors/{sensor_id}/readings` | List sensor readings | `get_current_user_context` | Pagination | `APIResponse[SensorReadingListResponse]` | `devices.py` |
| POST | `/api/v1/edge/agents` | Register Edge Agent | JWT + `_ADMIN_ROLES` | `EdgeAgentRegisterRequest` | `APIResponse[EdgeAgentRegisterResponse]` | `edge_agents.py` |
| GET | `/api/v1/edge/agents` | List Edge Agents | `get_current_user_context` | — | `APIResponse[EdgeAgentListResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agents/{agent_id}/rotate-key` | Rotate Edge Agent key | JWT + `_ADMIN_ROLES` | — | `APIResponse[EdgeAgentRegisterResponse]` | `edge_agents.py` |
| DELETE | `/api/v1/edge/agents/{agent_id}` | Delete Edge Agent | JWT + `_STRICT_ADMIN_ROLES` | — | `APIResponse[dict]` | `edge_agents.py` |
| POST | `/api/v1/edge/discovery/sessions` | Create discovery session | JWT + `_ADMIN_ROLES` | `DiscoverySessionCreateRequest` | `APIResponse[DiscoverySessionResponse]` | `edge_agents.py` |
| GET | `/api/v1/edge/discovery/sessions` | List discovery sessions | `get_current_user_context` | Pagination | `APIResponse[DiscoverySessionListResponse]` | `edge_agents.py` |
| GET | `/api/v1/edge/discovery/sessions/{session_id}` | Get discovery session | `get_current_user_context` | — | `APIResponse[DiscoverySessionResponse]` | `edge_agents.py` |
| DELETE | `/api/v1/edge/discovery/sessions/{session_id}` | Delete discovery session | JWT + `_STRICT_ADMIN_ROLES` | — | `APIResponse[dict]` | `edge_agents.py` |
| POST | `/api/v1/edge/discovery/cameras/{discovered_id}/confirm` | Confirm discovered camera | JWT + `_ADMIN_ROLES` | `DiscoveryConfirmRequest` | `APIResponse[DiscoveryConfirmResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/discovery/cameras/{discovered_id}/reject` | Reject discovered camera | JWT + `_ADMIN_ROLES` | `DiscoveryRejectRequest` | `APIResponse[DiscoveryRejectResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/heartbeat` | Heartbeat + command poll | `require_edge_agent_auth` | `EdgeAgentHeartbeatRequest` | `APIResponse[EdgeAgentHeartbeatResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/discovery/{session_id}/results` | Submit discovery results | `require_edge_agent_auth` | `DiscoveryResultSubmitRequest` | `APIResponse[DiscoverySessionResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/cameras/status` | Report camera statuses | `require_edge_agent_auth` | `AgentCameraStatusReportRequest` | `APIResponse[dict]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/pairing/request` | Request pairing code (`OPX-...`) | None | `EdgePairingRequestCreate` | `APIResponse[EdgePairingRequestResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/pairing/poll` | Poll pairing status | Pairing secret hash | `EdgePairingPollRequest` | `APIResponse[EdgePairingPollResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agents/pair` | Approve pairing code | JWT + `_ADMIN_ROLES` | `EdgeAgentPairConfirmRequest` | `APIResponse[EdgeAgentResponse]` | `edge_agents.py` |
| GET | `/api/v1/edge/agent/streams/desired` | Desired WHIP streams + tokens | `require_edge_agent_auth` | — | `APIResponse[DesiredStreamsResponse]` | `edge_agents.py` |
| POST | `/api/v1/edge/agent/streams/status` | Report stream status | `require_edge_agent_auth` | `AgentStreamStatusReportRequest` | `APIResponse[dict]` | `edge_agents.py` |
| POST | `/api/v1/edge/streams/authorize` | MediaMTX HTTP auth webhook | Stream JWT (`publish`/`read`) | `MediaMTXAuthRequest` | `{"status": "authorized"}` / 401 | `edge_agents.py` |
| POST | `/api/v1/events/ingest` | Ingest single CV event | `require_cv_producer_auth` (`X-Camera-Key`) | `CVEventIngest` | `APIResponse[EventIngestResponse]` | `events.py` |
| POST | `/api/v1/events/batch` | Ingest batch CV events | `require_cv_producer_auth` (`X-Camera-Key`) | `CVFrameResultIngest` | `APIResponse[EventBatchIngestResponse]` | `events.py` |
| GET | `/api/v1/events` | List events | **`get_current_factory_id` (NO JWT!)** | Filters | `APIResponse[List[EventResponse]]` | `events.py` |
| GET | `/api/v1/events/{event_id}` | Get single event | **`get_current_factory_id` (NO JWT!)** | — | `APIResponse[EventResponse]` | `events.py` |
| GET | `/api/v1/incidents` | List incidents | `get_current_user_context` | Filters + pagination | `APIResponse[IncidentListResponse]` | `incidents.py` |
| GET | `/api/v1/incidents/{incident_id}` | Get incident | `get_current_user_context` | — | `APIResponse[IncidentResponse]` | `incidents.py` |
| POST | `/api/v1/incidents` | Create incident manually | JWT + `_PRIVILEGED_ROLES` | `IncidentCreate` | `APIResponse[IncidentResponse]` | `incidents.py` |
| PATCH | `/api/v1/incidents/{incident_id}` | Update incident | JWT + `_PRIVILEGED_ROLES` | `IncidentUpdate` | `APIResponse[IncidentResponse]` | `incidents.py` |
| PATCH | `/api/v1/incidents/{incident_id}/acknowledge` | Acknowledge (`under_review`) | JWT + `_PRIVILEGED_ROLES` | — | `APIResponse[IncidentResponse]` | `incidents.py` |
| PATCH | `/api/v1/incidents/{incident_id}/resolve` | Resolve incident | JWT + `_PRIVILEGED_ROLES` | `Optional[IncidentResolveRequest]` | `APIResponse[IncidentResponse]` | `incidents.py` |
| POST | `/api/v1/rules` | Create safety rule | **`get_current_factory_id` (NO JWT!)** | `SafetyRuleCreate` | `APIResponse[SafetyRuleResponse]` | `rules.py` |
| GET | `/api/v1/rules` | List safety rules | **`get_current_factory_id` (NO JWT!)** | Filters | `APIResponse[SafetyRuleListResponse]` | `rules.py` |
| GET | `/api/v1/rules/{rule_id}` | Get safety rule | **`get_current_factory_id` (NO JWT!)** | — | `APIResponse[SafetyRuleResponse]` | `rules.py` |
| PUT | `/api/v1/rules/{rule_id}` | Update safety rule | **`get_current_factory_id` (NO JWT!)** | `SafetyRuleUpdate` | `APIResponse[SafetyRuleResponse]` | `rules.py` |
| PATCH | `/api/v1/rules/{rule_id}/status` | Toggle safety rule | **`get_current_factory_id` (NO JWT!)** | `SafetyRuleStatusUpdate` | `APIResponse[SafetyRuleResponse]` | `rules.py` |
| DELETE | `/api/v1/rules/{rule_id}` | Delete safety rule | **`get_current_factory_id` (NO JWT!)** | — | `APIResponse[dict]` | `rules.py` |
| GET | `/api/v1/analytics/overview` | Workforce user/role counts | `get_current_user_context` | — | `APIResponse[Dict]` | `analytics.py` |
| GET | `/api/v1/analytics/attendance` | Proxy attendance metrics | `get_current_user_context` | Date filters | `APIResponse[Dict]` | `analytics.py` |
| GET | `/api/v1/analytics/incidents` | Incident analytics | `get_current_user_context` | Date filters | `APIResponse[Dict]` | `analytics.py` |
| GET | `/api/v1/analytics/productivity` | Proxy productivity metrics | `get_current_user_context` | Date + thresholds | `APIResponse[Dict]` | `analytics.py` |
| GET | `/api/v1/analytics/camera-coverage` | Camera uptime & gaps | `get_current_user_context` | `period_hours` | `APIResponse[Dict]` | `analytics.py` |
| GET | `/api/v1/analytics/summary` | Consolidated summary | `get_current_user_context` | Date + `period_hours` | `APIResponse[Dict]` | `analytics.py` |
| POST | `/api/v1/assistant/ask` | Hybrid RAG query | `get_current_user_context` | `AssistantQueryIn` | `APIResponse[Dict]` | `assistant.py` |
| GET | `/api/v1/assistant/conversations` | List conversations | `get_current_user_context` | `q`, `limit` | `APIResponse[List[Dict]]` | `assistant.py` |
| GET | `/api/v1/assistant/conversations/{conversation_id}` | Get conversation history | `get_current_user_context` | — | `APIResponse[Dict]` | `assistant.py` |
| PATCH | `/api/v1/assistant/conversations/{conversation_id}` | Rename conversation | `get_current_user_context` | `ConversationRenameIn` | `APIResponse[Dict]` | `assistant.py` |
| DELETE | `/api/v1/assistant/conversations/{conversation_id}` | Delete conversation | `get_current_user_context` | — | `APIResponse[Dict]` | `assistant.py` |
| POST | `/api/v1/assistant/actions/execute` | Execute AI action | `get_current_user_context` + service RBAC | `ActionExecutionIn` | `APIResponse[Dict]` | `assistant.py` |
| GET | `/api/v1/assistant/sources` | Retrieve RAG citations | `get_current_user_context` | `q` | `APIResponse[List[Dict]]` | `assistant.py` |
| GET | `/api/v1/assistant/health` | RAG/LLM health | `get_current_user_context` | — | `APIResponse[Dict]` | `assistant.py` |
| POST | `/api/v1/reports/generate` | Generate PDF/Excel report | `get_current_user_context` | `ReportGenerateIn` | `APIResponse[Dict]` | `reports.py` |
| GET | `/api/v1/reports` | List reports | `get_current_user_context` | — | `APIResponse[List[Dict]]` | `reports.py` |
| GET | `/api/v1/reports/{report_id}` | Get report metadata | `get_current_user_context` | — | `APIResponse[Dict]` | `reports.py` |
| GET | `/api/v1/reports/{report_id}/download` | Download report artifact | `get_current_user_context` | — | `FileResponse` | `reports.py` |
| POST | `/api/v1/evidence/upload` | Upload base64 evidence | `get_current_user_context` | `EvidenceUploadJsonIn` | `APIResponse[Dict]` | `evidence.py` |
| GET | `/api/v1/evidence` | List evidence files | `get_current_user_context` | Filters + pagination | `APIResponse[Any]` | `evidence.py` |
| GET | `/api/v1/evidence/{evidence_id}` | Get evidence metadata | `get_current_user_context` | — | `APIResponse[Dict]` | `evidence.py` |
| GET | `/api/v1/evidence/{evidence_id}/download` | Download evidence bytes | `get_current_user_context` | — | `Response` (binary) | `evidence.py` |
| POST | `/api/v1/evidence/{evidence_id}/verify-integrity` | Re-hash SHA-256 check | `get_current_user_context` | — | `APIResponse[Dict]` | `evidence.py` |
| WS | `/ws/events`, `/api/v1/ws/events` | Legacy WS event stream | Origin + JWT in query | `token`, `factory_id` | JSON frames | `websockets.py` |
| WS | `/ws/v2/events`, `/api/v1/ws/v2/events` | Ticket WS event stream | Origin + 1-time Redis ticket + 5s recheck | `ticket` | JSON frames | `websockets.py` |

---

## 5. Database Schema & PostgreSQL Audit

### ORM Models (`backend/app/models/*.py` — 25 Tables, 15 Enums)
1. **Tenant & Auth (`tenant.py`)**: `factories`, `users` (`CITEXT` email, lockout fields), `auth_tokens` (partial index for active tokens), `roles`, `permissions`, `role_permissions`, `factory_memberships` (composite PK `(factory_id, user_id)`).
2. **Operational (`operational.py`)**: `departments`, `cameras` (discovery columns: `mac_address`, `current_ip`, `previous_ip`, `manufacturer`, `model`, `onvif_supported`, `last_seen_at`), `sensors`, `monitoring_zones` (JSONB polygon `>= 3` points), `safety_rules` (`num_nonnulls(zone_id, department_id, sensor_id) <= 1`), `unobserved_gaps` (partial unique `unobserved_gaps_one_open` where `ended_at IS NULL`), `sensor_readings` (`RANGE` partitioned on `recorded_at`).
3. **Incidents & Evidence (`incidents.py`)**: `incidents` (`resolved_at` constraint when `state == 'resolved'`), `events` (`num_nonnulls(camera_id, sensor_id) = 1`, bbox `[0,1]` checks), `evidence_files` (`storage_key LIKE 'f/' || factory_id::text || '/%'`, SHA-256), `alerts`, `notification_targets`, `alert_deliveries`.
4. **Edge & Discovery (`edge.py`)**: `edge_agents`, `camera_discovery_sessions`, `discovered_cameras`, `edge_pairing_requests`.
5. **AI & RAG (`ai.py`)**: `ai_conversations`, `ai_messages`, `ai_documents`, `ai_document_chunks` (`VectorOrJSON(1536)`), `ai_audit_logs`.

### Logical Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    FACTORIES ||--o{ FACTORY_MEMBERSHIPS : has
    USERS ||--o{ FACTORY_MEMBERSHIPS : belongs_to
    ROLES ||--o{ FACTORY_MEMBERSHIPS : assigned_via
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included_in
    USERS ||--o{ AUTH_TOKENS : owns

    FACTORIES ||--o{ DEPARTMENTS : contains
    FACTORIES ||--o{ CAMERAS : owns
    DEPARTMENTS ||--o{ CAMERAS : scopes
    FACTORIES ||--o{ SENSORS : owns
    DEPARTMENTS ||--o{ SENSORS : scopes
    CAMERAS ||--o{ MONITORING_ZONES : defines
    CAMERAS ||--o{ UNOBSERVED_GAPS : tracks_downtime
    SENSORS ||--o{ SENSOR_READINGS : emits

    FACTORIES ||--o{ SAFETY_RULES : defines
    SAFETY_RULES ||--o{ EVENTS : matched_by
    CAMERAS ||--o{ EVENTS : emits
    SENSORS ||--o{ EVENTS : emits
    INCIDENTS ||--o{ EVENTS : groups
    EVENTS ||--o{ EVIDENCE_FILES : attaches
    INCIDENTS ||--o{ ALERTS : triggers
    ALERTS ||--o{ ALERT_DELIVERIES : delivers
    NOTIFICATION_TARGETS ||--o{ ALERT_DELIVERIES : receives

    FACTORIES ||--o{ EDGE_AGENTS : registers
    EDGE_AGENTS ||--o{ CAMERA_DISCOVERY_SESSIONS : executes
    CAMERA_DISCOVERY_SESSIONS ||--o{ DISCOVERED_CAMERAS : finds
    CAMERAS ||--o{ DISCOVERED_CAMERAS : matched_to

    FACTORIES ||--o{ AI_CONVERSATIONS : scopes
    USERS ||--o{ AI_CONVERSATIONS : owns
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
    FACTORIES ||--o{ AI_DOCUMENTS : stores
    AI_DOCUMENTS ||--o{ AI_DOCUMENT_CHUNKS : splits_into
    FACTORIES ||--o{ AI_AUDIT_LOGS : records
```

### Migrations (`backend/migrations/versions/`) & Verification Status
- **`0001_smart_camera_edge_ai.py`**: Adds 7 discovery columns to `cameras`; creates `edge_agents`, `camera_discovery_sessions`, `discovered_cameras`.
- **`0002_edge_rls_auth_fn.py`**: Creates/hardens `NOLOGIN BYPASSRLS` role `operix_edge_auth`, `SECURITY DEFINER` function `public.authenticate_edge_agent(uuid, varchar)`, and enables `ENABLE` + `FORCE ROW LEVEL SECURITY` (`factory_id = public.app_factory_id()`) on `edge_agents`, `camera_discovery_sessions`, `discovered_cameras`.
- **`0003_edge_pairing_requests.py`**: Creates `edge_pairing_requests` (no RLS, nullable `factory_id`/`agent_id` without FK).
- **Schema Verification Distinction:**
  - *Defined in source code:* All 25 tables (`backend/app/models/*.py`).
  - *Defined in Alembic migrations:* Only `cameras` discovery columns + 4 `edge_*` tables (`0001`–`0003`); Core MVP and `ai_*` tables lack Alembic migrations in this directory.
  - *Live Neon PostgreSQL verification:* **NOT VERIFIED** (restricted by audit safety rules).

---

## 6. Smart Camera & Edge Agent Architecture (`EdgeAgent/`)

### End-to-End Camera Lifecycle
1. **Zero-Config Pairing (`EdgeAgent/app/main.py:auto_pair`):** If `EDGE_AGENT_ID`/`EDGE_AGENT_KEY` and `.agent_credentials.json` are absent, agent calls `POST /api/v1/edge/agent/pairing/request` and displays `AUTO-PAIRING CODE: OPX-XXXXXX`. Admin enters code in **Settings -> Cameras -> Pair Agent** (`POST /api/v1/edge/agents/pair`); agent polls `/api/v1/edge/agent/pairing/poll` and saves credentials via `credentials_store.save_credentials()`.
2. **Heartbeat & Command Polling (`EdgeAgent/communication/heartbeat.py`):** Every `15.0s` (`heartbeat_interval_s`), sends `POST /api/v1/edge/agent/heartbeat` with `X-Agent-Id` and `X-Agent-Key` (validated on PostgreSQL via `SECURITY DEFINER` `public.authenticate_edge_agent` before setting tenant RLS GUCs).
3. **LAN Discovery (`EdgeAgent/discovery/`):** On `discover_cameras` command, runs:
   - ONVIF WS-Discovery UDP multicast (`239.255.255.250:3702`, `ws_discovery.py`) + heuristic vendor match (`onvif_discovery.py`).
   - Bounded TCP/554 scan (`max_hosts_per_cidr=256`, 32 threads, `network_scanner.py`).
   - ARP MAC resolution (`arp -a <ip>`, `mac_resolver.py`).
   - Credential redaction (`sanitize_camera_report`, `device_info.py`) before submitting to `POST /api/v1/edge/agent/discovery/{session_id}/results`.
4. **Backend Matching & Admin Review (`DiscoveryService`):** Matches `confirmed` MAC addresses against existing `Camera` rows (`matched` or `ip_updated`, preserving `previous_ip`), flags mismatches as `conflict`, and waits for admin `confirm` / `reject` (`POST /api/v1/edge/discovery/cameras/{id}/confirm|reject`).
5. **Offline Queue & Gaps:** `BackendClient.post_with_queue()` buffers up to 200 items in memory on `5xx`/network errors (drops `4xx`). However, `EdgeAgent/monitoring/connection_monitor.py` (`check_cameras_health`) and `BackendClient.report_camera_statuses()` are **not wired** into `EdgeAgent/app/main.py`.

---

## 7. WebRTC & Live Streaming Architecture

### Data Flow
`IP Camera (RTSP :554)` → `EdgeAgent (StreamManager + FFmpeg)` → `WHIP (HTTPS POST SDP + Bearer JWT)` → `MediaMTX v1.9.3` ↔ `FastAPI (/api/v1/edge/streams/authorize)` → `WHEP (HTTPS POST SDP + Bearer JWT)` → `React WebRTCPlayer (<video>)`

### Component Responsibilities
- **Backend (`StreamService`, `backend/app/services/stream_service.py`):**
  - Deterministic stream path: `factory_{factory_id}/cam_{camera_id}`.
  - Short-lived scoped stream JWT (`create_stream_token`, default `180s` TTL) with `type="webrtc_stream"`, `action` (`publish`/`read`), `factory_id`, `camera_id`, `path`.
  - `GET /api/v1/edge/agent/streams/desired`: Returns active factory cameras with RTSP URLs, WHIP URL, and publish token (Edge Agent auth only; never exposed to React).
  - `GET /api/v1/devices/cameras/{id}/stream-info`: Returns `whep_url`, read token, `ice_servers` (STUN/TURN from env), and `stream_status_tracker` state (RTSP credentials stripped).
  - `POST /api/v1/edge/streams/authorize`: MediaMTX HTTP webhook parsing `query="jwt=..."` or `Authorization: Bearer ...` and verifying signature, expiry, path, action, and active `Camera` ownership under `set_tenant_context`.
- **Edge Agent (`StreamManager`, `WHIPCameraPublisher`):**
  - Polls `/streams/desired` every heartbeat cycle; stops publishers for disabled/removed cameras; prevents duplicate `camera_id` publishers; refreshes/restarts publishers `45s` before token expiry; redacts RTSP credentials in logs.
  - `WHIPCameraPublisher` (`whip_publisher.py`): Probes RTSP via `ffprobe`; uses `-c:v copy` if H.264 compatible, else transcodes (`libx264`, `yuv420p`, `baseline`, `-bf 0`, `ultrafast`, `zerolatency`, `1500k` bitrate cap), with `-ts_buffer_size 4194304 -handshake_timeout 10000` and exponential backoff (`2s..30s`).
  - **Gap:** `WHIPCameraPublisher._run_loop()` does not post runtime `offline`/`reconnecting` updates to `/api/v1/edge/agent/streams/status` if FFmpeg exits repeatedly.
- **MediaMTX (`infra/mediamtx/`):** Local dev (`mediamtx.yml`, `127.0.0.1:8889`, UDP `:8189`) and VPS template (`mediamtx.vps.yml`, behind Caddy TLS + optional `coturn`).
- **Frontend (`WebRTCPlayer.jsx`, `CameraFeedCard.jsx`, `LiveMonitoringPage.jsx`, `FactoryOverviewPage.jsx`):** Native `RTCPeerConnection` + `POST` SDP to `whep_url` with `Authorization: Bearer <token>`, states `connecting` / `live` / `reconnecting` / `offline` / `error`, exponential backoff `2s..30s`, `zIndex: 1` `<video>` below `zIndex: 2` detection overlays.

### Testing Distinction (Verified vs Historical)
- **Tested Locally (Synthetic + Unit):** Backend WebRTC suite (`backend/tests/test_webrtc_streaming.py`), EdgeAgent suite (`EdgeAgent/tests/test_edge_agent.py`), and earlier isolated synthetic `testsrc -> WHIP -> MediaMTX -> WHEP -> Browser <video>` verification.
- **Tested with Real Hardware / External Network (Historical Session Evidence):** User-reported live stream from `192.168.1.8` through AWS EC2 `13.61.7.51` (`https://13-61-7-51.sslip.io`) + Fly.io + Vercel worked on `LiveMonitoringPage` after `aa359f9`; `FactoryOverviewPage` fix (`218d822`) was pushed to `main` and `vite build` passed, though post-`218d822` live Dashboard playback was **not re-verified in this audit**.

---

## 8. AI & Computer Vision Audit

- **Implemented Standalone Modules:**
  - `AI/providers/ultralytics_provider.py` (`UltralyticsProvider`) + `AI/providers/mock_provider.py` (`MockSafetyProvider`).
  - `AI/adapters/`: `PPEAdapter`, `FallAdapter`, `FireAdapter`, `PersonTrackingAdapter`, `SafetyViolationAdapter`.
  - `AI/inference/` (`ModelManager`, `InferenceEngine`, `InferenceScheduler`), `AI/video/rtsp_ingestion.py` (`RTSPCameraWorker`), `AI/pipeline/event_processor.py` (`SafetyEventProcessor`).
  - `member_1_person_tracking/src/person_tracking.py` (`PersonTrackingModule`: `yolo26n.pt` + ByteTrack + polygon zones).
  - `Computer Vision/member_2_fall_detection/src/fall_detection_module.py` (`FallDetectionModule`: `yolo26n-pose.pt` + temporal fall rules).
  - Real trained checkpoint on disk: `weights/best_v2.pt` (19,199,066 bytes).
- **Actual Integration State:** **NOT INTEGRATED.** Neither `EdgeAgent/` nor `backend/app/` imports or executes any CV model. `POST /api/v1/events/ingest` (`X-Camera-Key`) and `POST /api/v1/devices/cameras/{id}/detections` exist as backend ingestion contracts awaiting an external/edge CV worker.

---

## 9. AI Assistant, LLM & RAG Audit

### LLM Providers & Switching (`backend/ai-services/llm_rag_assistant/`)
- `AssistantSettings` (`config/settings.py`) reads `LLM_PROVIDER` (`openai` | `groq` | `ollama` | `mock`; defaults to `"openai"`, also set to `"openai"` in `backend/fly.toml`).
- `llm_provider.py` implements `OpenAILLMProvider` (`gpt-4o-mini`, 3 retries on `429/5xx`), `GroqLLMProvider` (`openai/gpt-oss-120b`, 3 retries), `OllamaLLMProvider` (`llama3.2`, 60s timeout, no retries), and `MockLLMProvider`.
- Missing `OPENAI_API_KEY` silently falls back to `MockLLMProvider`; missing `GROQ_API_KEY` raises `ValueError`.

### Structured Fallback (Exact Behavior)
- `HybridRAGService._synthesize_answer()` (`backend/app/services/hybrid_rag_service.py:550+`) does **NOT** fail over across LLM providers (e.g., OpenAI -> Groq).
- Instead, when `llm_provider == "mock"` OR `provider.generate(...)` raises any exception (quota exceeded `429`, timeout, network error), it catches the exception and performs **deterministic grounded synthesis** (`model_name="deterministic-rag-v2"`) directly from already-retrieved PostgreSQL operational/admin facts and top document chunks.

### RAG Pipeline & Gaps
1. **Production Path (`HybridRAGService`):**
   - Queries PostgreSQL (`Incident`, `Camera`, `Sensor`, `SafetyRule`, `Department`, `Event`, and RBAC-gated `User`/`EvidenceFile`) scoped by `factory_id`.
   - Queries `AIDocumentChunk` joined with `AIDocument` (`ai.py`, `VECTOR(1536)` on PostgreSQL) and computes cosine similarity **in Python** (token-overlap fallback if embeddings fail).
   - Persists chat history in `AIConversation` / `AIMessage` (`history_turns[-6:]` sent to LLM) and logs to `AIAuditLog`.
   - **Critical Gap:** No backend endpoint or migration script populates `ai_documents` / `ai_document_chunks`.
2. **Standalone `ai-services/llm_rag_assistant/` Path:** `KnowledgeIngestionPipeline` + `NumPyVectorStore` (`index.npz` + `chunks.json`) + in-memory `ConversationManager` exist, but `assistant.py` bypasses `OperixAssistantService` in production in favor of `HybridRAGService`.

---

## 10. Workforce Analytics (`analytics.py`, `workforce_analytics/`)

- **Endpoints (`backend/app/api/v1/endpoints/analytics.py`):** `/overview`, `/attendance`, `/incidents`, `/productivity`, `/camera-coverage`, `/summary`.
- **Implementation Notes (`workforce_analytics/analytics.py`):**
  - **Attendance & Productivity are PROXIES:** Derived from `Incident.reviewed_by` / `resolved_by` timestamps and counts (`activity_rate_pct`, `total_handled`) because no worker attendance/shift/timesheet table exists.
  - **Camera Coverage:** Derived from `unobserved_gaps` downtime intervals against active cameras over `period_hours`.
  - **Dashboard Integration:** `Frontend` `analyticsService.getOverviewMetrics()` calls `/api/v1/analytics/summary` and maps nested fields.

---

## 11. Incident, Event & Evidence Management

- **Events (`EventService`, `RuleEvaluationService`):** `POST /api/v1/events/ingest` (or `/batch`) deduplicates by client UUID (`on_conflict_do_nothing`), matches enabled `SafetyRule`s by scope (`sensor` -> `zone` -> `department` -> `global`), confidence, duration, and threshold, sets `event.rule_id`, and broadcasts `safety_event` over WebSocket.
- **Gap — No Automatic Incident Creation:** `EventService` and `RuleEvaluationService` do **not** create `Incident` records or trigger `Alert`/`AlertDelivery` rows. Incidents are created manually (`POST /api/v1/incidents`) or via `AIActionService`.
- **Evidence (`incident_evidence/`, `evidence.py`):** Uploads base64 snapshots/clips to `<EVIDENCE_STORAGE_DIR>/f/{factory_id}/{event_id}/{evidence_id}{ext}` with atomic `os.replace`, path-traversal protection, and SHA-256 verification (`/verify-integrity`). Not automatically invoked by `EventService` or `EdgeAgent`.

---

## 12. Frontend Architecture (`Frontend/`)

- **Stack:** React 18, Vite 6, React Router v6, Chart.js, Lucide icons.
- **State & Networking:** `AuthContext` (`operix_token`, `operix_refresh_token`, `operix_auth_session`), `DataContext` (global `Promise.allSettled` sync + WS full-resync on events), `apiClient.js` (15s timeout, 401 refresh lock, `{status, data}` unwrap), `websocketService.js` (`/ws/v2/events?ticket=...` with legacy `/ws/events?token=...` fallback).
- **Pages (27 total):** Live backend integration across Dashboard, Live Monitoring, Incidents, Workforce Analytics, Thermal Monitoring, Rule Builder, AI Assistant, Reports, Settings (Cameras, Sensors, Users/Roles, Role Matrix, Factory), and Auth flows.
- **Incomplete / Local-Only Pages:**
  - `ZoneEditorPage.jsx`: Local SVG polygon editor only (`/api/v1/zones` does not exist on backend).
  - `ProfilePage.jsx`: Display name edit updates local state/storage only (not persisted to backend).
  - `FactorySettingsPage.jsx`: Notification targets panel is a placeholder (`/factories/current/notification-targets` pending).
  - `IncidentsPage.jsx`: Evidence upload file input is gated behind `isMockEnabled('evidence')`.

---

## 13. Deployment & Infrastructure Audit

| Component | Configuration | Status |
|---|---|---|
| Backend (`operix-backend.fly.dev`) | `backend/fly.toml`, `backend/Dockerfile` (`python:3.12-slim`, `512mb`, `/health` check) | **Deployed** (live DB/secrets not modified) |
| Frontend (`operix-graduation-project-2027.vercel.app`) | `Frontend/vercel.json`, `Frontend/netlify.toml`, `.github/workflows/ci-cd.yml` | **Deployed** (external Vercel git link) |
| PostgreSQL (`Neon`) | `DATABASE_URL`, RLS migrations `0001`–`0003` | **Configured / NOT VERIFIED directly** |
| MediaMTX (`v1.9.3`) | `infra/mediamtx/mediamtx.yml` (local), `mediamtx.vps.yml` (VPS + Caddy + Coturn) | **Locally working; AWS EC2 `13.61.7.51` reported deployed** |
| Edge Agent | `EdgeAgent/start_agent.ps1`, `EdgeAgent/app/main.py`, FFmpeg `9.1` | **Locally working on Windows LAN** |
| Redis | `REDIS_URL` required at FastAPI startup (`fail-closed` in `main.py`) | **Configured** |

---

## 14. Testing & Code Quality Report (Observed in This Audit)

| Suite | Command Executed | Result | Notes |
|---|---|---|---|
| EdgeAgent & AI Pipeline | `python -m pytest EdgeAgent/tests AI/tests -v` | **11 passed in 0.42s** | Clean pass |
| Person Tracking | `python -m pytest member_1_person_tracking/tests` | **1 collection error** | Missing `cv2` in global Python env |
| Backend (excluding live PG) | `python -m pytest tests --ignore=tests/test_live_postgres.py -q` | **231 passed, 26 errors, 9 warnings** | 26 SQLite setup `OperationalError`s in `test_event_incident_integration.py`, `test_rule_evaluation.py`, `test_rules.py` |
| Frontend Production Build | `Set-Location Frontend; npm.cmd run build` | **Passed (`built in 6.55s`)** | Chunk size warning (`index.js` 655.68 kB) |
| Frontend Auth & UI Node Suites | `node src/services/__tests__/authService.test.js` & `uiAuditVerification.test.js` | **30/30 passed; 33/33 passed** | `package.json` lacks `"test"` script; not run in CI |
| Live Neon PostgreSQL (`test_live_postgres.py`) | Skipped | **NOT VERIFIED** | Restricted by audit safety rules |

---

## 15. Security Audit

| Severity | Finding | Evidence |
|---|---|---|
| **CRITICAL** | Unauthenticated `GET /api/v1/events`, `GET /api/v1/events/{id}`, and all 6 `/api/v1/rules` endpoints accept `X-Factory-Id` (or default factory) via `get_current_factory_id` without `get_current_user_context` JWT auth. | `backend/app/api/v1/endpoints/events.py`, `rules.py` |
| **HIGH** | `access_token` (`operix_token`) and `refresh_token` (`operix_refresh_token`) are always stored in `localStorage` even when `keepSignedIn=false` (XSS token theft risk). | `Frontend/src/services/authService.js:433,496-498`, `apiClient.js:65` |
| **HIGH** | `websocketService.js` falls back to `/ws/events?token=<jwt>` in URL query parameters if `ws-ticket` fails, exposing long-lived JWTs in logs/history. | `Frontend/src/services/websocketService.js:129-132` |
| **HIGH** | `EdgeAgentConfig.verify_tls` (`EDGE_VERIFY_TLS`) is parsed but never wired into `urllib.request.urlopen` in `BackendClient`. | `EdgeAgent/app/config.py`, `EdgeAgent/communication/backend_client.py` |
| **MEDIUM** | `ProtectedRoute` only checks `isAuthenticated` (not roles); `AuthContext.switchRole` mutates client role in storage; `AppLayout` only gates `Viewer`. | `Frontend/src/components/common/ProtectedRoute.jsx`, `AppLayout.jsx`, `AuthContext.jsx` |
| **MEDIUM** | `CredentialRedactingFilter` scrubs `record.msg` only, not `record.args`. | `EdgeAgent/app/logging/logger.py` |
| **MEDIUM** | No client-side size/extension validation before Base64 encoding in `IncidentsPage` evidence upload (currently gated behind mock flag). | `Frontend/src/pages/incidents/IncidentsPage.jsx:161-181` |
| **LOW / INFO** | `DEFAULT_CV_API_KEY` and `SECRET_KEY` defaults exist for dev; production relies on Fly.io secrets. Stream tokens are properly short-lived (`180s`), camera-scoped, and sent via `Authorization: Bearer` header. | `backend/app/core/config.py`, `security.py`, `stream_service.py` |

---

## 16. Module Integration Map

```mermaid
flowchart LR
    Cam["IP Cameras (RTSP :554)"] -->|RTSP H.264/HEVC| Edge["EdgeAgent (Windows)"]
    Edge -->|Pair / Heartbeat / Discovery / Desired Streams| API["FastAPI Backend (Fly.io)"]
    Edge -->|FFmpeg WHIP + Bearer JWT| MTX["MediaMTX (AWS EC2 / Local)"]
    MTX -->|POST /edge/streams/authorize| API
    React["React Frontend (Vercel)"] -->|REST + JWT + WS Ticket| API
    MTX -->|WHEP WebRTC Video| React
    API -->|SQLAlchemy + RLS| DB[("PostgreSQL / Neon")]
    API -->|WS Tickets / State| Redis[("Redis")]
    API -->|Op Facts + Chunks| LLM["OpenAI / Groq / Ollama"]
    API -.->|Deterministic Fallback| DB

    CV["Standalone CV (AI/ + M1 + M2 + best_v2.pt)"] -.->|Unwired| Edge
    CV -.->|POST /events/ingest| API
    API -.->|No auto Incident creation| Inc["Incident & Alert Engine"]
    NumPyRAG["ai-services NumPyVectorStore"] -.->|Unwired from HybridRAG| API
```

*(Solid lines = implemented & connected; dashed lines = fallback, unwired, or planned).*

---

## 17. Project Status Matrix

| Module | Implementation Status | Testing Status | Integration Status | Remaining Work |
|---|---|---|---|---|
| Auth, Users, Roles & RBAC | COMPLETE | PARTIALLY COMPLETE (`pytest` + Node tests) | COMPLETE | Wire `ProtectedRoute` role guards; move tokens off `localStorage` |
| Smart Camera Discovery & Pairing | COMPLETE | COMPLETE (`test_smart_camera_discovery_ai.py`) | COMPLETE | Wire `connection_monitor.py` health checks into `EdgeAgent/app/main.py` |
| WebRTC Live Streaming (WHIP/WHEP) | COMPLETE | PARTIALLY COMPLETE (local + synthetic + real cam; post-`218d822` Dashboard not re-tested) | COMPLETE | Report FFmpeg crash status back to `/streams/status`; verify Dashboard live stream |
| Computer Vision (`AI/`, M1, M2) | PARTIALLY COMPLETE | PARTIALLY COMPLETE (`AI/tests` pass; M1 needs `cv2`) | NOT IMPLEMENTED | Wire CV workers to RTSP/EdgeAgent and `POST /events/ingest` |
| AI Assistant & Hybrid RAG | PARTIALLY COMPLETE | PARTIALLY COMPLETE (`test_ai_security_and_rag.py`, `test_rag_camera_integration.py`) | PARTIALLY COMPLETE | Populate `ai_documents`/`ai_document_chunks` (`pgvector`) or unify with `NumPyVectorStore` |
| Workforce Analytics | PARTIALLY COMPLETE | PARTIALLY COMPLETE | COMPLETE | Add real shift/attendance model (currently incident-activity proxy) |
| Incidents, Rules & Evidence | PARTIALLY COMPLETE | FAILING SETUP (26 SQLite setup errors in `test_rules`/`test_rule_evaluation`/`test_event_incident_integration`) | PARTIALLY COMPLETE | Auto-create `Incident` + `Alert` + `EvidenceFile` from rule-matched `Event`s; add JWT to `/events` & `/rules` |
| Frontend SPA (`Frontend/`) | COMPLETE | PARTIALLY COMPLETE (`vite build` + 2 Node suites; not run in CI) | COMPLETE | Persist `ProfilePage` edits, implement `/zones` & notification targets, enable live evidence upload |
| DB Migrations & RLS | PARTIALLY COMPLETE | NOT VERIFIED on live Neon | PARTIALLY COMPLETE | Add baseline Alembic migrations for Core MVP & `ai_*` tables |

---

## 18. Technical Debt & Missing Work (Prioritized)

- **P0 — Critical Security Gap (`events.py`, `rules.py`):** `GET /api/v1/events`, `GET /api/v1/events/{id}`, and all `/api/v1/rules` endpoints use `get_current_factory_id` without `get_current_user_context` JWT auth. *Impact:* Unauthenticated callers can read/mutate factory rules and events using `X-Factory-Id`. *Fix:* Require `get_current_user_context` + role checks.
- **P0 — Missing Core & AI Alembic Migrations (`backend/migrations/versions/`):** Only `0001`–`0003` exist; Core MVP and `ai_*` tables are missing from Alembic history. *Fix:* Generate baseline/consolidated migrations after inspecting live Neon state.
- **P1 — Unwired Computer Vision Pipeline (`AI/`, `EdgeAgent/`, `member_1_person_tracking/`, `member_2_fall_detection/`):** Real weights (`best_v2.pt`) and inference modules exist but are not connected to `EdgeAgent` or `backend`. *Fix:* Add CV worker reading RTSP/frames and posting to `/api/v1/events/ingest` or `/cameras/{id}/detections`.
- **P1 — No Automatic Event-to-Incident Pipeline (`event_service.py`, `rule_evaluation_service.py`):** Rule-matched CV events do not create `Incident` rows or trigger `Alert`/`EvidenceFile` capture. *Fix:* Add incident creation & snapshot capture hook post-rule-match.
- **P1 — 26 SQLite Setup Errors in Backend Test Suite (`test_rules.py`, `test_rule_evaluation.py`, `test_event_incident_integration.py`):** Fixture schema setup fails under SQLite. *Fix:* Align test DB fixture DDL/PostgreSQL type compilers (or run against ephemeral PostgreSQL in CI).
- **P1 — Disconnected Vector Document Ingestion (`HybridRAGService` vs `NumPyVectorStore`):** `ai_document_chunks` has no ingestion endpoint in `backend/`. *Fix:* Wire document upload/ingestion into `ai_documents`/`ai_document_chunks`.
- **P2 — EdgeAgent Runtime Health Gaps (`EdgeAgent/app/main.py`, `whip_publisher.py`):** `connection_monitor.py` is unused; `WHIPCameraPublisher` doesn't report `offline`/`reconnecting` on FFmpeg failures; `verify_tls` is unused.
- **P2 — Frontend Security & Partial Pages:** `localStorage` JWT storage, legacy WS `?token=` fallback, unpersisted `ProfilePage` edits, stubbed `ZoneEditorPage` & notification targets, and missing CI test step for `Frontend/src/services/__tests__/`.
- **P3 — Workforce Analytics Proxy Metrics:** Attendance and productivity rely on incident review/resolve counts rather than shift/worker telemetry.

---

## 19. New Development Phase Readiness & Recommended Sequence

### Stable & Reusable Foundations
- Auth/JWT/RBAC (`app/core/security.py`, `app/api/deps.py`, `AdminService`), Tenant RLS (`0002_edge_rls_auth_fn.py`, `set_tenant_context`), Smart Camera Discovery & Pairing (`DiscoveryService`, `EdgeAgent/discovery/`), WebRTC Streaming (`StreamService`, `StreamManager`, `WHIPCameraPublisher`, `WebRTCPlayer.jsx`), Evidence Storage (`incident_evidence`), and Hybrid RAG Orchestrator (`HybridRAGService`). Do **not** duplicate these services.

### Recommended Next-Phase Sequence
1. **Security & Test Hygiene First (Blockers):** Add `get_current_user_context` + RBAC to `events.py` and `rules.py`; fix the 26 SQLite test setup errors and add Frontend Node tests to `.github/workflows/ci-cd.yml`.
2. **Database & Migration Alignment:** Verify live Neon schema and backfill missing Alembic migrations for Core MVP and `ai_*` tables.
3. **End-to-End AI Detection Loop:** Wire `AI/` (`best_v2.pt`, M1 Person Tracking, M2 Fall Detection) into an Edge/Worker pipeline → `POST /api/v1/events/ingest` → auto-create `Incident` + capture `EvidenceFile` snapshot + `Alert` delivery.
4. **RAG Knowledge Base & Frontend Completions:** Add `ai_documents` ingestion API, backend `/zones` CRUD for `ZoneEditorPage`, notification target persistence, and verify Dashboard live playback on `218d822`.

---

## 20. Important Files & Directories Reference

- **Backend Entry & Core:** `backend/app/main.py`, `backend/app/api/v1/router.py`, `backend/app/api/deps.py`, `backend/app/core/{config,database,db_target,security,websocket,errors}.py`
- **Backend Models & Migrations:** `backend/app/models/{tenant,operational,incidents,edge,ai,enums}.py`, `backend/migrations/versions/{0001,0002,0003}_*.py`
- **Backend Services:** `backend/app/services/{device_service,discovery_service,stream_service,event_service,rule_service,rule_evaluation_service,incident_service,hybrid_rag_service,ai_security_service,ai_action_service,admin_service}.py`
- **AI & CV:** `AI/{providers,adapters,inference,video,pipeline}/`, `weights/best_v2.pt`, `member_1_person_tracking/src/person_tracking.py`, `Computer Vision/member_2_fall_detection/src/fall_detection_module.py`, `backend/ai-services/{llm_rag_assistant,workforce_analytics,incident_evidence}/`
- **Edge Agent & MediaMTX:** `EdgeAgent/{app/main.py,app/config.py,start_agent.ps1,discovery/,streaming/,communication/,monitoring/}`, `infra/mediamtx/{mediamtx.yml,mediamtx.vps.yml,REMOTE_STREAMING_DEPLOYMENT.md}`
- **Frontend:** `Frontend/src/{App.jsx,context/AuthContext.jsx,context/DataContext.jsx,services/apiClient.js,services/websocketService.js,components/common/WebRTCPlayer.jsx,components/common/CameraFeedCard.jsx,pages/**/*.jsx}`
- **Deployment & CI:** `backend/Dockerfile`, `backend/fly.toml`, `Frontend/vercel.json`, `.github/workflows/ci-cd.yml`
