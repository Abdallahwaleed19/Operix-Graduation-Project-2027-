# OPERIX — REMAINING BLOCKERS REPORT

**Updated:** 2026-12-21  
**Branch / HEAD:** `main` @ `bdeb36dc2f8004b76ea92f149708d1908ddae8ed` (uncommitted local workspace preserved cleanly)

Every unresolved blocker and partially blocked area is documented below with exact root cause, fix status, files changed, observed tests, remaining external requirements, and human approval requirements.

---

## Blocker 1 — AI Services Missing Runtime Dependencies & Database Integration

- **Root Cause:**
  1. System Python `3.14.10` (`C:\Users\DELL\AppData\Local\Programs\Python\Python314\python.exe`) has `fastapi`, `sqlalchemy`, `pydantic`, `psycopg`, `torch` (`2.15.0+cpu`), `torchvision` (`0.29.2+cpu`), and `numpy` (`2.5.5`), but does **not** have `openpyxl`, `reportlab`, `cv2`, `pandas`, `ultralytics`, `pypdf`, `fitz`, `lap`, or `psycopg2` installed globally.
  2. `backend/ai-services/requirements.txt` omitted `numpy`, `openpyxl`, and `reportlab`, while `backend/ai-services/llm_rag_assistant/requirements.txt` declared `psycopg2-binary` even though the backend uses `psycopg[binary]>=3.2.3`, and `DatabaseKnowledgeLoader` passed raw `postgresql://` URLs without switching to `postgresql+psycopg://` when `psycopg2` was absent.
  3. Earlier `run_all_tests.py` ran without a PostgreSQL `DATABASE_URL` (`test_ingestion.py` & `test_end_to_end.py` failed with `sqlalchemy.exc.ArgumentError`), and `workforce_analytics` standalone tests intentionally call `test_connection(session=None)` (returning `False` and skipping `51` tests because Phase 2 removed independent engine creation in favor of backend-injected `Session`).
- **Fixed?:** **Partially Fixed (Code & Requirements Fixed; Offline PyPI Wheels Missing in Sandbox)**
- **Files Changed:**
  - `backend/ai-services/llm_rag_assistant/ingestion/database_loader.py` (added `_normalize_sync_pg_url()` normalizing `postgres://` / `postgresql://` / `postgresql+psycopg2://` -> `postgresql+psycopg://` when `psycopg` is installed without `psycopg2`).
  - `backend/ai-services/requirements.txt` (added `numpy>=2.0.0`, `openpyxl>=3.1.5`, `reportlab>=4.2.5`).
  - `backend/ai-services/llm_rag_assistant/requirements.txt` (aligned driver to `psycopg[binary]>=3.2.3`).
- **Tests Performed:**
  - `python "scratch\run_rag_pg_tests.py"` (ephemeral PG 19 with Alembic `head` + seeded synthetic factory/rules/cameras/incidents + raw `postgresql://` URL): **`22 passed in 5.87s`** (`test_ingestion.py` + `test_end_to_end.py`).
  - Offline `pytest` across `incident_evidence/tests`, `reports_generation/tests/{test_report_data,test_report_service,test_reports_security}`, `workforce_analytics/tests`, and `llm_rag_assistant/tests/{test_assistant,test_agentic_actions,test_initial_setup,test_retrieval,test_phase3_4_security}`: **`150 passed, 51 skipped, 12 subtests passed in 9.71s`** (`0` failed; `51` skipped by design because `workforce_analytics.database.test_connection()` requires a backend-injected `Session`).
  - Full `run_all_tests.py` (`$env:APP_ENV="test"; $env:TEST_MODE="1"` with no `DATABASE_URL`): **13 errors** strictly from environment missing `openpyxl` (`1`), missing `reportlab` (`7`), and unset `DATABASE_URL` (`5`), plus `12` DB skips.
- **Remaining External Requirements:** Create a dedicated backend virtualenv on an online host and run `pip install -r backend/requirements.txt` (includes `openpyxl>=3.1.5` and `reportlab>=4.2.5`) + `pip install -r backend/ai-services/llm_rag_assistant/requirements.txt`, then run `reports_generation/tests/test_excel_generator.py` and `test_pdf_generator.py`.
- **Human Approval Required?:** **No** for installing approved repo requirements in a virtualenv on target hosts.

---

## Blocker 2 — Supabase Live Production Verification & Pre-`0005` FK Constraint

- **Root Cause:**
  1. Live Supabase PostgreSQL was not accessed during verification per strict production-safety constraints.
  2. `DataBase/DDL/Operix_Supabase_Setup.sql` originally declared `fk_discovered_matched_camera ... ON DELETE SET NULL` without column scoping (`(matched_camera_id)`), which fails in PostgreSQL when deleting a matched `cameras` row (`null value in column "factory_id" of relation "discovered_cameras" violates not-null constraint`).
  3. Local PG 19 also lacks the `vector` (`pgvector`) extension binary.
- **Fixed?:** **Code, DDL & Read-Only Tooling Fixed; Live Supabase Execution Deferred**
- **Files Changed:**
  - `DataBase/DDL/Operix_Supabase_Setup.sql` (`ON DELETE SET NULL (matched_camera_id)`).
  - `backend/migrations/versions/0005_fix_discovered_camera_fk.py` (reversible Alembic migration revising `0004`).
  - `scripts/verify_supabase_readonly.py` (strictly `SET TRANSACTION READ ONLY` inspector verifying runtime role, all `29` ORM tables, `alembic_version`, `citext` + `vector` extensions, `FORCE RLS` across `21` tables, helper functions, zero-context tenant isolation, and `fk_discovered_matched_camera`).
  - `SUPABASE_SETUP.md`, `backend/tests/test_postgresql_force_rls.py`, `backend/tests/test_smart_camera_discovery_ai.py`.
- **Tests Performed:**
  - `python "scripts\verify_supabase_readonly.py" --url "postgresql://operix_app:..." --allow-missing-vector` on isolated PG 19.0: **`overall_ok: true`** (`29/29` ORM tables, `version_num=0005_fix_discovered_camera_fk`, `rolsuper=false`, `rolbypassrls=false`, `21/21` `FORCE RLS` tables, `0` rows exposed without context, `fk_discovered_matched_camera` `ON DELETE SET NULL (matched_camera_id)`).
  - `python "scratch\run_pg_tests.py"`: **`10 passed in 47.38s`**.
- **Remaining External Requirements:** Run `scripts/verify_supabase_readonly.py` (without `--allow-missing-vector`) against Supabase using the production DB URL to confirm `vector` extension, `NOBYPASSRLS` role, and whether `ALTER TABLE discovered_cameras ... ON DELETE SET NULL (matched_camera_id)` must be applied on pre-`0005` Supabase instances.
- **Human Approval Required?:** **Yes** — connecting to and executing verification/DDL changes on live Supabase requires explicit operator approval.

---

## Blocker 3 — Edge Agent Stale Credentials (`HTTP 401` on `/heartbeat` & `/streams/desired`)

- **Root Cause:** Local file `EdgeAgent/.agent_credentials.json` has **not** been replaced and still holds stale `agent_id = 68141c33-a93e-4f3a-ac62-303039ebc9eb` for `backend_url = https://operix-backend.fly.dev`, while `EdgeAgent/.env` sets `OPERIX_BACKEND_URL=https://operix-backend.fly.dev` with empty `EDGE_AGENT_ID` and `EDGE_AGENT_KEY`. Because `backend_url` matches, `EdgeAgentConfig` loads the stale ID/key instead of triggering `auto_pair()`, causing `HTTP 401` against the migrated backend database.
- **Fixed?:** **Verified Unchanged Intentionally; Safe Re-Pairing Procedure Documented & Tested (`test_stage3_streaming_resilience.py`)**
- **Files Changed:** `EDGE_AGENT_GUIDE.md` (added explicit Safe Re-Pairing Procedure); preserved `EdgeAgent/.agent_credentials.json` untouched per rules. Also fixed a shutdown/reconnect `is_streaming` thread-join race in `EdgeAgent/streaming/whip_publisher.py` and `EdgeAgent/tests/test_phase_4_3a_pipeline.py`.
- **Tests Performed:**
  - Inspected `EdgeAgent/.agent_credentials.json` and `EdgeAgent/.env` metadata safely without exposing `agent_key`.
  - `pytest EdgeAgent\tests`: all **`26`** tests passed including `test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`, `test_backend_client_handles_http_401_without_wiping_streams`, and `test_config_ignores_stored_credentials_for_different_backend_url`.
- **Remaining External Requirements:** Operator revokes/removes old agent `68141c33-a93e-4f3a-ac62-303039ebc9eb` (or rotates key) in Operix Web UI, backs up `EdgeAgent/.agent_credentials.json` (`Move-Item EdgeAgent\.agent_credentials.json EdgeAgent\.agent_credentials.json.bak`), restarts `.\EdgeAgent\start_agent.ps1`, and approves the generated `OPX-...` pairing code in the Admin UI.
- **Human Approval Required?:** **Yes** — rotating/removing credential files on the Edge host and approving live pairing in the production Admin UI require operator action.

---

## Blocker 4 — Alerts Lifecycle Completeness & Audit Gaps

- **Root Cause & Current Status Review (No Duplicate Lifecycle Added):**
  - **Implemented & Verified:**
    - `Alert` & `AlertDelivery` creation inside `EventService` (`FORCE RLS`) whenever a matched `SafetyRule` requires `notify=True`.
    - Deduplication: Backend `EventService` enforces `event_id` idempotency and links subsequent events for an active rule/incident (including `fall_ended`) without duplicating `Alert` records; Frontend `mergeRealtimeAlert` & `AlertsPage` deduplicate live WS + REST page 1.
    - REST API (`backend/app/api/v1/endpoints/alerts.py`, `alert_service.py`): `GET /api/v1/alerts` (filters: `severity`, `status`, `incident_id`, `camera_id`, `from_date`, `to_date`) and `GET /api/v1/alerts/{alert_id}` (linked `incident`, `events`, `deliveries`).
    - Incident Acknowledgment & Resolution: Handled at linked Incident level via `PATCH /api/v1/incidents/{id}/acknowledge` (`under_review`, `reviewed_by`, `reviewed_at`) and `PATCH /api/v1/incidents/{id}/resolve` (`resolved`, `resolved_by`, `resolved_at`, `resolution_note`).
    - WebSocket & Frontend Sync: `EventService` broadcasts `alert_created` (including `event_id` & `camera_id`), `IncidentService` broadcasts `incident_acknowledged` / `incident_resolved`, and `DataContext.jsx` syncs `/incidents` and `/alerts` cleanly.
  - **Missing / Deferred Features (Not Implemented):**
    1. Per-alert `read` / `unread` tracking columns, endpoints (`PATCH /api/v1/alerts/{id}/read`), and UI badge persistence (`Navbar` bell currently counts open `incidents`, not unread `alerts`).
    2. Alert-level acknowledgment/resolution state machine (`AlertStatus` enum contains `pending`, `dispatched`, `failed` only; acknowledgment/resolution lives strictly on `Incident`).
    3. Asynchronous background delivery worker to dispatch queued `AlertDelivery` rows over live SMTP / Telegram / SMS channels and transition delivery rows from `queued` -> `sent` / `failed`, plus Notification Target CRUD endpoints/UI.
    4. Dedicated core `audit_logs` ORM model/table for alert/incident mutation logs (currently `incidents` tracks `reviewed_by`/`resolved_by` timestamps, `alert_deliveries` tracks attempt counts/errors, and `ai_audit_logs` audits AI actions/sensitive queries).
- **Fixed?:** **Reviewed & Documented (No Duplicate Lifecycle Introduced)**
- **Files Changed:** Documentation only for this blocker in this final pass (`event_service.py` `camera_id` + `event_id` added earlier and verified).
- **Tests Performed:** `test_alerts_api_force_rls.py` (`2/2` in PG19), `test_event_incident_integration.py` (incl. `alert_created` `camera_id` + `event_id`), Playwright Chrome `TC-B04` & `TC-B06`.
- **Remaining External Requirements:** Product/team decision on whether to expand `AlertStatus` + add `alert_reads` / `notification_targets` CRUD / SMTP-Telegram dispatch worker post-graduation MVP.
- **Human Approval Required?:** **Yes** — schema changes (`alerts` / `audit_logs`) and external notification provider credentials require team/product approval.

---

## Blocker 5 — Computer Vision Dependencies, Missing Weights, GPU Sandbox Restrictions & Physical Camera

- **Root Cause:**
  1. Weight file `yolo26n.pt` for `member_1_person_tracking` is missing locally (`allow_missing_weights=True` skips cleanly).
  2. Two additional external CV GitHub model repositories referenced in roadmap planning do not exist in this repository.
  3. Isolated GPU venvs at `%LOCALAPPDATA%\Operix\venvs\operix-cv-{ppe,fall}` cannot be read or executed inside this sandboxed session (`PermissionError: [Errno 13] Permission denied` on `pyvenv.cfg` outside sandbox allow-list, plus no PyPI network access), and system Python 3.14 lacks `cv2`, `pandas`, `ultralytics`, `jsonschema`, and `lap`.
  4. Physical factory LAN RTSP camera and remote VPS MediaMTX + TURN traversal are unavailable inside the local isolated sandbox.
- **Fixed?:** **Safe Code Containment Verified; CPU/Mock & Pure-Python Tests Executed; External Hardware/GPU Env Unchanged**
- **Files Changed:** None required in `Computer Vision/` or `AI/`.
- **Tests Performed (CPU / Python 3.14):**
  - `EdgeAgent\tests` + `AI\tests` + pure-Python CV submodule tests (`test_cleaning.py`, `test_discovery.py`, `test_error_analysis.py`, `test_event_schema.py`): **`41 passed, 2 skipped`** (`38.07s`). `2 skipped` in `AI/tests` due to absent `cv2`/`pandas`.
  - Confirmed remaining CV submodule tests fail at pytest collection strictly on missing `jsonschema`, `pandas`, and `cv2` (`test_adapter.py`, `test_annotations.py`, `test_keypoints.py`, `test_temporal_logic.py`, `test_camera_adapter.py`, `test_dev_replay.py`, `test_live_log.py`, `test_module_interface.py`, `test_person_tracking.py`).
- **Remaining External Requirements:**
  1. Supply `yolo26n.pt` under `member_1_person_tracking/` (gitignored).
  2. Supply the two remaining external CV repositories (or confirm 2-model scope for demo) and onboard via `MULTI_MODEL_CV_GUIDE.md`.
  3. Run GPU inference validation on an unlocked host with `%LOCALAPPDATA%\Operix\venvs\operix-cv-{ppe,fall}` and perform physical LAN RTSP camera + WAN MediaMTX/TURN streaming verification.
- **Human Approval Required?:** **Yes** — supplying external weights/repos, running unsandboxed GPU checks, and accessing live factory camera hardware require user/team execution.

---

## Blocker 6 — Additional Pending Platform Items & Release Governance

- **Root Cause & Status:**
  - `ZoneEditorPage.jsx` displays a warning banner because persistent `/api/v1/zones` CRUD endpoints are not yet exposed by backend.
  - All local changes (`181` changed paths: `87` modified, `94` untracked, `0` staged) remain uncommitted on `main`.
- **Remaining External Requirements:** Manual Git commit/push review, Fly.io/Vercel deployment & secret verification, and optional future zone/notification-target CRUD API implementation.
- **Human Approval Required?:** **Yes** — committing, pushing, and deploying to Fly.io / Vercel / Supabase require explicit authorization.
