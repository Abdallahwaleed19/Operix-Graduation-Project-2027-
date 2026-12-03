# Contract Questions & Unclear Specifications (Phase 15)

The following secondary operations exist in the Frontend UI (`RegisterPage`, `ForgotPasswordPage`, `CamerasPage`, `FactorySettingsPage`) but do not have corresponding endpoints in the current `openapi.json` (`be13c9f`). **No undocumented endpoints or fields were invented.**

---

## Q-1: Self-Registration, Email Verification & Password Reset (`/api/v1/auth`)
- **Owner:** Seif (Core Backend)
- **Current Contract:** `auth.py` implements `POST /login`, `GET /me`, `POST /refresh`, `POST /logout`, and `POST /ws-ticket`. New users are onboarded by administrators via `POST /api/v1/users/invite`.
- **Question:** Will public self-registration (`/auth/register`), email verification (`/auth/verify-email`), and password reset (`/auth/forgot-password`, `/auth/reset-password`) be added, or should `RegisterPage` and `ForgotPasswordPage` be replaced with an Admin-invitation / activation-token flow?
- **Proposed Contract (Proposal Only):**
  - `POST /api/v1/auth/activate` with `{ token, password }` for invited users.
  - `POST /api/v1/auth/password-reset/request` with `{ email }` and `POST /api/v1/auth/password-reset/confirm` with `{ token, new_password }`.

---

## Q-2: Hard Delete for Cameras & Sensors (`/api/v1/devices`)
- **Owner:** Seif (Core Backend)
- **Current Contract:** `devices.py` provides `POST /api/v1/devices/cameras/{camera_id}/toggle` and `POST /api/v1/devices/sensors/{sensor_id}/toggle` to deactivate devices, without `DELETE` endpoints.
- **Question:** Is soft-deactivation via `/toggle` the intended permanent behavior (to preserve historical incident/sensor foreign keys), or will `DELETE /api/v1/devices/cameras/{id}` / `DELETE /api/v1/devices/sensors/{id}` be added?

---

## Q-3: Notification Targets Persistence (`/api/v1/factories/notifications`)
- **Owner:** Seif (Core Backend)
- **Current Contract:** `factories.py` provides `GET /api/v1/factories/current` and `PATCH /api/v1/factories/current` (`name`, `timezone`, `evidence_retention_days`). No endpoint exists yet for factory alert notification targets (SMS/Email/Webhook recipients) displayed in `FactorySettingsPage.jsx`.
- **Question:** Where will factory alert notification targets be stored and managed?
- **Proposed Contract (Proposal Only):**
  - `GET /api/v1/factories/current/notification-targets`
  - `POST /api/v1/factories/current/notification-targets` (`{ channel, target, min_severity, enabled }`)
  - `DELETE /api/v1/factories/current/notification-targets/{id}`

---

## Q-4: Multi-Factory Switching on `GET /api/v1/auth/me`
- **Owner:** Seif (Core Backend)
- **Current Contract:** `LoginRequest` and `RefreshRequest` accept optional `factory_id`, and `MeData` returns `{ user_id, factory_id, role, full_name, email }`.
- **Question:** Will an endpoint (e.g. `GET /api/v1/auth/factories` or `memberships[]` inside `MeData`) be provided so a user belonging to multiple factories can list and switch their active `factory_id` via `POST /api/v1/auth/refresh`?
