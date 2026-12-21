# Phase 5 Backend Audit (S-1 through S-5)

## Router & Endpoint Inventory (`backend/app/api/v1/router.py`, prefix `/api/v1`)

| Milestone | Module / Endpoint Group | Status | Key Observations |
| :--- | :--- | :--- | :--- |
| **S-1** | `auth.py` (`/api/v1/auth/*`) | **Verified** | Implements `POST /login` (5-attempt / 15-min lockout, active user & membership checks), `GET /me`, `POST /refresh` (`with_for_update()` + replay detection), `POST /logout`, `POST /ws-ticket`. No `/register` or password-reset endpoints. |
| **S-2** | `devices.py` (`/api/v1/devices/*`) | **Verified** | Tenant-scoped Cameras & Sensors CRUD, toggle, thermal readings; masks embedded RTSP credentials; enforces `_DEVICE_ADMIN_ROLES` (`safety_supervisor`, `factory_manager`, `factory_admin`, `platform_admin`). |
| **S-3** | `incidents.py` (`/api/v1/incidents/*`) | **Verified** | Tenant-scoped list/get/acknowledge/resolve; enforces `_PRIVILEGED_ROLES`; post-commit WebSocket broadcast safety verified by `test_broadcast_not_executed_when_commit_fails`. |
| **S-4** | `users.py`, `roles.py`, `factories.py` | **Verified** | `GET /users`, `GET /users/{id}`, `POST /users/invite`, user updates; `GET /roles`, `GET /roles/permissions`, membership role assignment with hierarchy checks; `GET/PATCH /factories/current`. |
| **S-5** | `config.py`, `websockets.py`, `main.py` | **Verified (Updated for Port 3000)** | `CORSMiddleware` + `_is_ws_origin_allowed()` validate `ALLOWED_ORIGINS`. Updated defaults to include Vite's `http://localhost:3000` and `http://127.0.0.1:3000` alongside `5173`. |

## Security & Tenancy Observations

- `set_tenant_context(db, factory_id=..., user_id=...)` is called on scoped DB dependencies; in PostgreSQL it sets `app.factory_id`, while on SQLite it is a documented no-op.
- `main.py` lifespan requires reachable Redis (`REDIS_URL`) for WebSocket ticket replay protection (`getdel`), failing fast if Redis is down.
- Automated Phase 5 test suites (`test_config.py`, `test_auth_endpoints.py`, `test_devices_api.py`, `test_incidents_api.py`, `test_admin_s4_api.py`, `test_cors_and_ws_origin.py`): **34/34 PASSED**.
