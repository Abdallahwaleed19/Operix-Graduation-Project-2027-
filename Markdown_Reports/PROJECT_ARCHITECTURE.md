# Operix — System Architecture Guide

## Overview

Operix is a multi-tenant Industrial AI Safety Platform built to ingest real-time video streams from RTSP/IP and thermal cameras at the factory edge, execute Computer Vision safety models without duplicating camera connections, evaluate deterministic safety rules in the backend, isolate tenant data with PostgreSQL Row-Level Security (`FORCE RLS`), and surface live video, events, incidents, alerts, workforce analytics, reports, and an LLM/RAG assistant in a bilingual React SPA.

---

## High-Level Architecture

```mermaid
flowchart LR
    CAM["IP / RTSP Cameras"] -->|"RTSP (Single Reader)"| FFMPEG["Edge Agent FFmpeg Process"]
    FFMPEG -->|"-f whip (H264/Opus)"| MTX["MediaMTX Server (:8889 WHIP/WHEP, :8189 ICE)"]
    FFMPEG -->|"rawvideo pipe:1 (no 2nd RTSP)"| AIW["EdgeAIWorker + InferenceOrchestrator"]
    AIW -->|"Normalized CV Events"| DISP["AsyncEventDispatcher + SQLiteOfflineQueue"]
    DISP -->|"POST /api/v1/edge/agent/events"| API["FastAPI Backend (:8000)"]
    MTX -->|"POST /api/v1/edge/streams/authorize"| API
    API -->|"FORCE RLS (app.factory_id, app.user_id)"| PG[("PostgreSQL / Supabase")]
    API -->|"WS Tickets & Auth Rate Limits"| REDIS[("Redis 8.2")]
    API -->|"LLM / Embeddings"| LLM["OpenAI / Ollama / Mock (dev/test only)"]
    UI["React + Vite Frontend"] -->|"REST (Bearer JWT + X-Factory-Id)"| API
    UI <-->|"WS /ws/v2/events (Ticket Auth)"| API
    UI -->|"WebRTC WHEP SDP (Stream JWT)"| MTX
```

---

## Core Layers & Directories

| Layer | Primary Path | Key Technologies | Responsibilities |
| :--- | :--- | :--- | :--- |
| **Edge Agent** | `EdgeAgent/` | Python, FFmpeg, SQLite, `httpx` | Agent pairing (`OPX-`), heartbeat, discovery sync, single-FFmpeg WHIP + rawvideo branching, `EdgeAIWorker`, persistent offline event delivery queue. |
| **Multi-Model CV Framework** | `AI/` | PyTorch, Ultralytics, ByteTrack (inside model modules) | `ModelRegistry` config loader, `ModelManager`, `InferenceEngine`, `InferenceOrchestrator`, `ResultAggregator`, domain providers & adapters. |
| **Local CV Model Packages** | `Computer Vision/`, `member_1_person_tracking/` | YOLOv8 / Pose / ByteTrack | `operix-ppe-detection` (`best_repacked.pt`), `member_2_fall_detection` (`yolo26n-pose.pt`), `member_1_person_tracking` (`PersonTrackingModule`). |
| **Backend Core API** | `backend/app/` | FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2 | Auth (JWT + refresh rotation + WebSocket tickets + IP rate limiting), multi-tenant RBAC, devices/streaming auth, rules/event/incident/alert pipeline, WebSockets. |
| **AI & Data Services** | `backend/ai-services/` | PostgreSQL/SQLite, NumPy, OpenAI/Ollama, ReportLab, OpenPyXL | Hybrid SQL+Vector RAG assistant (`HybridRAGService`), RBAC-guarded `AIActionService`, `WorkforceAnalyticsService`, `ReportService`, `EvidenceUploadService` (`SHA-256`). |
| **Streaming Broker** | `infra/mediamtx/` | MediaMTX (`mediamtx.yml`, `mediamtx_host.yml`) | WHIP publish & WHEP browser playback gated by HTTP callback `/api/v1/edge/streams/authorize`. |
| **Web Frontend** | `Frontend/src/` | React 18, Vite 6, React Router 6, Chart.js | Factory overview dashboard, live WebRTC monitoring + bounding boxes, Events, Alerts, Incidents + Evidence integrity, Rule Builder, Analytics, Reports, Assistant, Settings, `ErrorBoundary`. |

---

## End-to-End Safety Event Pipeline

1. **Frame Acquisition (`EdgeAgent/streaming/whip_publisher.py`):** A single FFmpeg child process pulls the camera's RTSP stream, publishes H.264 over WHIP to MediaMTX, and simultaneously tees scaled `rgb24` raw frames to `stdout` into a bounded drop-oldest queue (`maxsize=4`) so AI never blocks live video.
2. **Multi-Model Inference (`AI/inference/orchestrator.py`):** `EdgeAIWorker` passes each frame to `InferenceOrchestrator.process_frame()`, which enforces per-camera model routing, per-model `target_fps`, per-camera tracker state isolation, exception containment, and `ResultAggregator` deduplication into `NormalizedDetection` (`CVEventIngest` compatible).
3. **Reliable Delivery (`EdgeAgent/communication/backend_client.py`):** Events flow through `AsyncEventDispatcher` and `SQLiteOfflineQueue`. Heartbeats coalesce via `replace_existing=True`, while `/events` items are prioritized and never deleted until HTTP `2xx` or non-retryable `4xx` acknowledgment. On `5xx`, flushing halts cleanly for exponential backoff.
4. **Backend Lifecycle (`backend/app/services/event_service.py`):** Authenticated Edge Agents post to `POST /api/v1/edge/agent/events` (with factory and camera ownership verification plus idempotency protection). Under PostgreSQL `FORCE RLS`, `EventService` persists the `Event`, invokes `RuleEvaluationService`, creates/updates/resolves the matching `Incident` (including `fall_ended` resolution), generates `Alert` and `AlertDelivery` records when configured, and broadcasts WebSocket updates strictly after commit.
5. **Real-Time Operator Console (`Frontend/src/`):** The browser connects to `/ws/v2/events?ticket=...` using short-lived single-use Redis tickets (`WS_TICKET_KEY`), merges live `safety_event` and `alert_created` payloads cleanly via `realtimeMerge.js`, renders normalized bounding boxes in `LiveMonitoringPage`, and links alerts/events directly to Incidents and Cameras.

---

## Known Incomplete / Pending Components

- **External CV Repositories:** Two external GitHub CV repositories referenced in project planning are not present in this repository and are **not integrated** (onboarding checklist documented in `MULTI_MODEL_CV_GUIDE.md` and `OPERIX_MULTI_MODEL_CV_REPORT.md`).
- **Missing Person-Tracking Weights:** `member_1_person_tracking` expects `yolo26n.pt`, which is not present locally (`allow_missing_weights=True` skips it gracefully until supplied).
- **Incomplete Frontend-to-Backend Modules:** `ZoneEditorPage` and factory Notification Target CRUD UI elements do not yet have dedicated backend REST CRUD endpoints (safety rules with `zone_id` / `department_id` / `sensor_id` work via `/rules`).
- **Production Cloud Verification:** Fly.io, Vercel, and Supabase live environments were not modified or verified in this audit/remediation pass.
