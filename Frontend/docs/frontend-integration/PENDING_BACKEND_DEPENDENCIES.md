# Pending Backend Dependencies (Status Update)

**Phase 5 Core APIs (S-1 through S-4) are now DELIVERED and INTEGRATED** (`b9e1911` / `be13c9f`).

All primary modules (`S-1` Auth, `S-2` Incidents, `S-3` Cameras & Sensors, `S-4` Users/Roles/Factory, plus all 6 Phase 4 modules) are connected to FastAPI and PostgreSQL.

## Remaining Optional / Secondary Gaps
Only non-blocking secondary operations remain open for Backend confirmation in [CONTRACT_QUESTIONS.md](./CONTRACT_QUESTIONS.md):
1. Self-registration / password-reset / activation endpoints (currently onboarded via Admin `/api/v1/users/invite`).
2. Optional `DELETE` endpoints for Cameras/Sensors (currently soft-deactivated via `/toggle`).
3. Factory alert notification target CRUD (`/api/v1/factories/current/notification-targets`).
4. Multi-factory list endpoint for users belonging to multiple factories.
