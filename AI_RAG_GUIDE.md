# Operix AI Assistant, Hybrid RAG, Analytics, Reports & Evidence Guide

## Overview

`backend/ai-services/` and `backend/app/services/` implement four integrated analytical subsystems exposed under `/api/v1` with factory-scoped PostgreSQL `FORCE RLS` via `get_tenant_db` and mapped exception handling (`adapt_ai_exception_to_operix_error` in `backend/app/api/ai_deps.py`).

---

## 1. Bilingual LLM/RAG Assistant (`HybridRAGService` + `AIActionService`)

- **Endpoints (`backend/app/api/v1/endpoints/assistant.py`):**
  - `POST /api/v1/assistant/ask` — Hybrid retrieval combining live factory SQL queries (`_retrieve_operational_sql`) with vectorized document chunk retrieval (`ai_documents` / `ai_document_chunks`).
  - `POST /api/v1/assistant/documents` — Document chunk ingestion endpoint persisting into `ai_documents` + `ai_document_chunks` (RBAC-protected, factory-scoped via `HybridRAGService.ingest_document()`).
  - `GET /api/v1/assistant/conversations` & `DELETE /api/v1/assistant/conversations/{id}` — Conversation persistence and ownership checks.
  - `POST /api/v1/assistant/actions/execute` — RBAC-guarded agentic actions (`resolve_incident`, `investigate_incident`, `toggle_rule`, etc.) with factory-scoped idempotency cache key `f"{factory_id}:{idempotency_key}"`.
- **LLM Providers (`backend/ai-services/llm_rag_assistant/providers/llm_provider.py`):**
  - Supports `openai`, `ollama`, and `mock` (`APP_ENV` guarded so production `APP_ENV=production` cannot silently degrade to `MockLLMProvider`).
- **Stage 5A Fixes Verified:**
  - Replaced `.limit(100)` incident totals in `_retrieve_operational_sql` with SQL `GROUP BY` aggregation.
  - Enforced factory-scoped idempotency and `"investigate_incident"` RBAC in `AIActionService`.

---

## 2. Workforce Analytics (`backend/ai-services/workforce_analytics/`)

- **Endpoints (`backend/app/api/v1/endpoints/analytics.py`):** `/summary`, `/workforce`, `/incidents`, `/camera-coverage` scoped through `get_tenant_db`.
- **Stage 5A Fixes Verified:**
  - `fetch_camera_coverage` now clamps `unobserved_gaps` inside `[now - period_hours, now]`.
  - Numeric zero durations (`0.00` hrs) are preserved with `is not None` checks instead of falsy coercion to `None`.

---

## 3. Automated Reports (`backend/ai-services/reports_generation/`)

- **Endpoints (`backend/app/api/v1/endpoints/reports.py`):** `GET /api/v1/reports`, `POST /api/v1/reports/generate` (`factory_admin`/`factory_manager`/`safety_supervisor`), `GET /api/v1/reports/{report_id}/download`.
- **Stage 5A & 5B Fixes Verified:**
  - Normalized field mapping between `WorkforceAnalyticsService` keys (`overall_coverage_pct`, `per_camera`, `by_role`, `by_severity`, `by_state`, `resolution_rate_pct`, `avg_time_to_resolve_hrs`) and `ReportDataService` / `ReportExportService`.
  - Fixed Excel output extension `.excel` -> `.xlsx`, added disk-backed report scanning in `list_reports()`, and updated Frontend `ReportsPage.jsx` to read `generated_at`.
  - **Dependency Caveat:** `openpyxl` and `reportlab` are declared in `backend/requirements.txt` but absent in system Python 3.14; PDF/Excel binary rendering tests (`test_pdf_generator.py`, `test_excel_generator.py`) were not run in Python 3.14 without a virtualenv containing those packages.

---

## 4. Incident Evidence (`backend/ai-services/incident_evidence/`)

- **Endpoints (`backend/app/api/v1/endpoints/evidence.py`):** Upload (supervisor+), list, download, and `POST /api/v1/evidence/{id}/verify-integrity`.
- **Stage 5A Fixes Verified:**
  - `EvidenceUploadService` validates WebP RIFF/WEBP bytes (`8:12 == b"WEBP"`) alongside existing JPEG/PNG/MP4 headers and enforces factory path containment.
  - `EvidenceIntegrityService.verify()` treats missing stored hashes (`stored_sha256 is None`) as `integrity_ok = False` (`"INTEGRITY UNIFIED"` -> `"INTEGRITY UNVERIFIED"`).
