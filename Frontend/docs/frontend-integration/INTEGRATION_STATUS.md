# Operix Integration Status

**Last Updated:** 2026-11-25 (Phase 5 Complete)  
**Backend Base Commit:** `be13c9f` (`b9e1911` Phase 5 Operational APIs)  
**Frontend Dual-Mode:** `VITE_USE_MOCK_DATA=false` (All Phase 4 & Phase 5 Modules Live)

---

## 1. Connected Modules (Live FastAPI + PostgreSQL)

| Module | Frontend Service | Backend Router | Status |
| :--- | :--- | :--- | :--- |
| **S-1: Core Authentication** | `authService.js`, `apiClient.js` | `/api/v1/auth/*` (`login`, `me`, `refresh`, `logout`, `ws-ticket`) | **Connected** |
| **S-2: Incidents CRUD** | `incidentService.js` | `/api/v1/incidents/*` (`GET`, `POST`, `PATCH`, `acknowledge`, `resolve`) | **Connected** |
| **S-3: Cameras & Sensors** | `cameraService.js`, `sensorService.js` | `/api/v1/devices/cameras/*`, `/api/v1/devices/sensors/*` (+ `/readings`) | **Connected** |
| **S-4: Users, Roles & Factory** | `userService.js`, `factoryService.js` | `/api/v1/users/*`, `/api/v1/roles/*`, `/api/v1/factories/current` | **Connected** |
| **A. Analytics** | `analyticsService.js` | `/api/v1/analytics/*` (6 endpoints) | **Connected** |
| **B. AI Assistant & Actions** | `assistantService.js` | `/api/v1/assistant/*` (5 endpoints) | **Connected** |
| **C. Reports** | `reportService.js` | `/api/v1/reports/*` (4 endpoints) | **Connected** |
| **D. Incident Evidence** | `incidentService.js` | `/api/v1/evidence/*` (5 endpoints) | **Connected** |
| **E. Safety Rules** | `ruleService.js` | `/api/v1/rules/*` (6 endpoints) | **Connected** |
| **F. Real-Time WebSockets** | `websocketService.js` | `/ws/v2/events` + `/api/v1/auth/ws-ticket` | **Connected** |

---

## 2. Secondary / Optional Endpoints (Under Clarification)
See [CONTRACT_QUESTIONS.md](./CONTRACT_QUESTIONS.md) for non-blocking secondary operations (self-registration, password reset, hard delete for devices, notification target CRUD).

---

## 3. Removed Features
- **Heatmaps & Tracking (`/heatmaps`)**: Permanently removed per specification; `/heatmaps` redirects to `/analytics`.
