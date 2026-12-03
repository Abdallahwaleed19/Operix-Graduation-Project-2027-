# Operix Verified FastAPI Endpoints (Phase 4 & Phase 5)

All endpoints below are verified against `docs/frontend-integration/openapi.json` (`be13c9f`) and [phase5-operational-apis.md](./phase5-operational-apis.md).

---

## S-1. Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/login` — Email/password login -> `{ access_token, refresh_token, expires_in, user }`.
- `GET /api/v1/auth/me` — Current authenticated user context (`user_id`, `factory_id`, `role`, `full_name`, `email`).
- `POST /api/v1/auth/refresh` — Rotate `{ refresh_token, factory_id? }` -> fresh tokens.
- `POST /api/v1/auth/logout` — Revoke `{ refresh_token }`.
- `POST /api/v1/auth/ws-ticket` — Issue single-use Redis-backed WebSocket ticket.

## S-2. Incidents Management (`/api/v1/incidents`)
- `GET /api/v1/incidents` — List incidents (`state`, `severity`, `incident_type`, `limit`, `offset`).
- `GET /api/v1/incidents/{incident_id}` — Get incident details.
- `POST /api/v1/incidents` — Create incident (`{ incident_type, severity }`).
- `PATCH /api/v1/incidents/{incident_id}` — Update `severity` or `resolution_note`.
- `PATCH /api/v1/incidents/{incident_id}/acknowledge` — Transition to `under_review` + WS broadcast.
- `PATCH /api/v1/incidents/{incident_id}/resolve` — Transition to `resolved` + WS broadcast.

## S-3. Cameras & Sensors (`/api/v1/devices`)
- `GET /api/v1/devices/cameras` — List cameras (`status`, `is_active`, `department_id`, `limit`, `offset`).
- `GET /api/v1/devices/cameras/{camera_id}` — Get camera details (embedded credentials masked).
- `POST /api/v1/devices/cameras` — Register camera.
- `PATCH /api/v1/devices/cameras/{camera_id}` — Update camera configuration.
- `POST /api/v1/devices/cameras/{camera_id}/toggle` — Toggle `is_active` and `status`.
- `GET /api/v1/devices/sensors` — List sensors (excludes `device_key_hash`).
- `GET /api/v1/devices/sensors/{sensor_id}` — Get sensor details.
- `POST /api/v1/devices/sensors` — Register sensor.
- `PATCH /api/v1/devices/sensors/{sensor_id}` — Update sensor configuration.
- `POST /api/v1/devices/sensors/{sensor_id}/toggle` — Toggle `is_active` and `status`.
- `GET /api/v1/devices/sensors/{sensor_id}/readings` — Retrieve historical sensor readings (`limit`, `offset`).

## S-4. Users, Roles & Factory Settings (`/api/v1/users`, `/roles`, `/factories`)
- `GET /api/v1/users` — List factory users.
- `GET /api/v1/users/{user_id}` — Get user details.
- `POST /api/v1/users/invite` — Invite user (`{ email, full_name, role_code }`).
- `PATCH /api/v1/users/{user_id}` — Update user (`full_name`, `status`, `membership_active`, `role_code`).
- `GET /api/v1/roles` — List canonical roles with permissions.
- `GET /api/v1/roles/permissions` — List canonical permissions.
- `GET /api/v1/roles/{role_id}` — Get single role details.
- `PATCH /api/v1/roles/memberships/{user_id}` — Assign role (`{ role_code }`).
- `GET /api/v1/factories/current` — Get current factory settings.
- `PATCH /api/v1/factories/current` — Update factory settings (`name`, `timezone`, `evidence_retention_days`).

## Phase 4 Modules (Verified)
- **Analytics:** `/api/v1/analytics/{overview,summary,attendance,incidents,productivity,camera-coverage}`
- **AI Assistant:** `/api/v1/assistant/{ask,sources,conversations/{id},health,actions/execute}`
- **Reports:** `/api/v1/reports/{generate, ,{id},{id}/download}`
- **Evidence:** `/api/v1/evidence/{upload, ,{id},{id}/download,{id}/verify-integrity}`
- **Rules:** `/api/v1/rules/{ ,{id},{id}/status}`
- **WebSockets:** `WS /ws/v2/events?ticket=<ticket>` and `WS /ws/events?token=<jwt>&factory_id=<uuid>`
