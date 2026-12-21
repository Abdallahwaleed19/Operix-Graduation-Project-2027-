# Frontend Compatibility Audit (`Frontend/src/services/`)

## Summary of Service-to-Backend Route Alignment

`Frontend/src/services/apiClient.js` sets `baseURL` to `VITE_API_BASE_URL || 'http://localhost:8000'` (no `/api/v1` suffix), so service calls must include `/api/v1/...`.

| Service File | Current Route Prefixing | Compatibility Status | Notes |
| :--- | :--- | :--- | :--- |
| `authService.js` | `/api/v1/auth/login`, `/me`, `/refresh`, `/logout`, `/ws-ticket` | **Fixed for Login/Session** | `register`, `verifyEmail`, `resendVerificationCode`, `forgot-password`, `validate-reset-token`, `reset-password` remain unsupported in Backend (live `register()` now throws `501 REGISTRATION_UNSUPPORTED`). |
| `analyticsService.js` | `/api/v1/analytics/*` | **Compatible** | Matches `backend/app/api/v1/endpoints/analytics.py`. |
| `assistantService.js` | `/api/v1/assistant/*` | **Compatible** | Matches `backend/app/api/v1/endpoints/assistant.py`. |
| `reportService.js` | `/api/v1/reports/*` | **Compatible** | Matches `backend/app/api/v1/endpoints/reports.py`. |
| `incidentService.js` | `/api/v1/incidents/*`, `/api/v1/evidence/*`, `/api/v1/analytics/shift-incidents` | **Compatible** | Matches `incidents.py`, `evidence.py`, `analytics.py`. |
| `websocketService.js` | `/api/v1/auth/ws-ticket` → `/ws/v2/events?ticket=...` | **Compatible** | Falls back to `/ws/events?token=...` if needed. |
| `cameraService.js` | `/devices/cameras*` (missing `/api/v1`) | **Mismatch (404 in live mode)** | Backend mounts at `/api/v1/devices/cameras*`; `modules.cameras` defaults to `true` (mock). |
| `sensorService.js` | `/devices/sensors*` (missing `/api/v1`) | **Mismatch (404 in live mode)** | Backend mounts at `/api/v1/devices/sensors*`; `modules.sensors` defaults to `true` (mock). |
| `userService.js` | `/users*`, `/roles/matrix` (missing `/api/v1`) | **Mismatch (404 in live mode)** | Backend mounts `/api/v1/users*` and `/api/v1/roles` / `/api/v1/roles/permissions` (no `/roles/matrix`); `modules.users` defaults to `true`. |
| `factoryService.js` | `/factory/settings`, `/factory/notifications*` | **Mismatch (404 in live mode)** | Backend mounts `/api/v1/factories/current`; `modules.factory` defaults to `true`. |
| `ruleService.js` | `/rules*` (missing `/api/v1`) | **Mismatch (404 in live mode)** | Backend mounts at `/api/v1/rules*`. |

## Frontend Build & Dependencies Check
- `npm --prefix Frontend run build` failed in this workspace because `Frontend/node_modules` is not installed (`'vite' is not recognized`).
- `node Frontend/src/services/__tests__/authService.test.js` ran and passed (`30/30 PASSED`).
