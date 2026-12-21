# Operix — Final Alerts, Notifications & Audit Logs Audit (`FINAL_ALERTS_NOTIFICATIONS_AUDIT.md`)

**Audit Date:** 2026-12-21  
**Scope:** Alert lifecycle, automatic background notification dispatch, Notification Targets CRUD, General Audit Logs (`audit_logs`), RBAC, tenant isolation, and secret redaction.

---

## 1. Executive Summary

- **Alert Lifecycle (`backend/app/api/v1/endpoints/alerts.py`, `backend/app/services/alert_service.py`):** Verified complete for listing with filters (`severity`, `status`, `is_read`, `lifecycle_state`, `incident_id`, `camera_id`, date range), unread count (`/api/v1/alerts/unread-count`), single/bulk mark-read (`/read`, `/mark-all-read`), alert-level acknowledge (`/acknowledge`) and resolve (`/resolve`) distinct from `AlertStatus` (delivery status) and `IncidentState`, WebSocket event broadcast (`alert_updated`), and RBAC (`viewer` can mark read; only `safety_supervisor`/`factory_manager`/`factory_admin`/`platform_admin` can acknowledge, resolve, or manually dispatch).
- **Automatic Background Dispatch — FIXED:** Previously, `NotificationDeliveryService.run_background_dispatch()` existed but was never invoked automatically when `EventService` queued `AlertDelivery` rows. In this pass, FastAPI `BackgroundTasks` post-commit scheduling of `NotificationDeliveryService.run_background_dispatch(factory_id, alert_id)` was wired into all event ingestion endpoints:
  - `POST /api/v1/events/ingest` (`backend/app/api/v1/endpoints/events.py`)
  - `POST /api/v1/events/batch` (`backend/app/api/v1/endpoints/events.py`)
  - `POST /api/v1/edge/agent/events` (`backend/app/api/v1/endpoints/edge_agents.py`)
  - `POST /api/v1/devices/cameras/{camera_id}/detections` (`backend/app/api/v1/endpoints/devices.py`)
- **Secret Leak Prevention — FIXED:** `NotificationDeliveryService._send_telegram()` now explicitly redacts `TELEGRAM_BOT_TOKEN` from both HTTP error bodies and transport exception strings before storing `AlertDelivery.error_detail`.
- **Notification Targets CRUD (`/api/v1/factories/current/notification-targets`):** Verified complete with admin-only RBAC (`factory_admin`, `platform_admin`), tenant isolation, and audit logging.
- **General Audit Logs (`/api/v1/audit-logs`, `AuditService`):** Verified complete with admin-only read RBAC (`403` for `viewer`/`safety_supervisor`), tenant scoping, and action recording across alerts, notification targets, and monitoring zones.

---

## 2. Verification Matrix (Real vs. Mocked vs. Blocked)

| Capability | Status | Verification Type | Notes |
|---|---|---|---|
| Alert creation, listing, filtering, unread count, mark read, mark all read | **PASS** | SQLite integration (`test_phase6_alerts_notifications_audit.py`) | RBAC + cross-factory `404` verified |
| Alert-level acknowledge & resolve distinct from delivery status & incident state | **PASS** | SQLite integration | Rejects re-acknowledging resolved alerts (`400`) |
| Automatic post-commit background notification dispatch on event ingest | **PASS (FIXED)** | SQLite integration (`test_automatic_background_dispatch_on_event_ingest`) | Queued `dashboard` delivery automatically moves to `sent` and parent `Alert.status` to `dispatched` |
| Delivery idempotency & bounded retries (`QUEUED` → `FAILED` → `ABANDONED`) | **PASS** | Unit/Integration with mocked SMTP & Telegram HTTP (`test_notification_delivery_idempotency_retries_smtp_and_telegram`) | Already-`SENT` rows are never re-dispatched |
| Telegram bot token redaction in transport errors | **PASS (FIXED)** | Unit test (`test_telegram_transport_error_redacts_bot_token`) | Token replaced with `[REDACTED]` |
| Notification Targets CRUD + RBAC + tenant isolation | **PASS** | SQLite integration (`test_notification_targets_crud_and_isolation`) | Cross-factory mutations return `404` |
| General `audit_logs` recording & admin-only query | **PASS** | SQLite integration | Cross-factory returns `0` rows |
| Live external Email (Resend/SMTP) & Telegram Bot API delivery | **BLOCKED (External Credentials)** | Not tested against live external gateways | Requires live `RESEND_API_KEY`/SMTP or `TELEGRAM_BOT_TOKEN` in production environment |
| Live external SMS / WhatsApp gateways | **NOT IMPLEMENTED** | Code inspection (`notification_delivery_service.py:82`) | Explicitly fails closed with `"external gateway is not configured"` |
| Live Supabase `0006` columns & `audit_logs` table | **REQUIRES HUMAN APPROVAL** | Not applied to live Supabase | See `FINAL_DATABASE_AUDIT.md` application plan |

---

## 3. Executed Test Evidence

- **Command:** `.\.venv\Scripts\python.exe -m pytest tests/test_phase6_alerts_notifications_audit.py -v` (in `backend/`, `PYTHONPATH=.;.\ai-services`)
- **Result:** **5 passed, 0 failed, 0 skipped** in `6.36s` (exit code `0`).
