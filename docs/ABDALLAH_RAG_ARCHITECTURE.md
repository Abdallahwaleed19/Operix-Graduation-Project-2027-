# Operix — Hybrid RAG Architecture & Step-by-Step Pipeline

## 1. Verified Architecture Diagram

```mermaid
flowchart TD
    UI["React Chat UI (AIAssistantPage.jsx)"] -->|"POST /api/v1/assistant/ask (JWT + X-Factory-Id)"| AUTH["JWT & Membership Guard (deps.py)"]
    AUTH -->|"AuthenticatedUser + get_tenant_db (RLS)"| SEC["AISecurityService (ai_security_service.py)"]
    SEC -->|"Category 3: Credentials / Prompt & SQL Injection"| DENY["Refuse + Log to ai_audit_logs"]
    SEC -->|"Category 2: Sensitive Data"| RBAC{"Has ai.sensitive_data.read?"}
    RBAC -->|"No (manager/supervisor/viewer)"| DENY
    RBAC -->|"Yes (factory_admin only) + Rate Limit"| ADMINSQL["Admin-Only ORM SQL + Field Whitelist + Audit Log"]
    SEC -->|"Category 1: Ordinary Ops"| OPSQL["Controlled ORM SQL (Incident, Event, Camera, Sensor, SafetyRule)"]
    OPSQL --> VEC["Vector/Lexical Chunk Search (ai_document_chunks filtered by factory_id & classification)"]
    ADMINSQL --> VEC
    VEC --> PROMPT["Context & Language Prompt Builder (Arabic/English)"]
    PROMPT -->|"LLM_PROVIDER=groq"| GROQ["Groq Cloud: openai/gpt-oss-120b"]
    GROQ -.->|"Fallback on error / mock mode"| DET["Deterministic Grounded Synthesis"]
    GROQ --> SAVE["Persist Turn (ai_conversations, ai_messages)"]
    DET --> SAVE
    SAVE -->|"Answer + KPIs + Chart + Citations + Actions + Follow-ups"| UI

    classDef mocked fill:#fff3cd,stroke:#d97706,stroke-dasharray: 5 5,color:#111;
    class VEC,DET mocked;
```

> **Visual Legend:** Solid nodes are fully operational in production (`Groq openai/gpt-oss-120b`, PostgreSQL ORM SQL, RBAC, `ai_audit_logs`, `ai_conversations`). Dashed amber nodes (`VEC` vector embeddings currently running in lexical fallback / `EMBEDDING_PROVIDER=mock`, and `DET` fallback) indicate mocked/fallback components.

---

## 2. Step-by-Step Execution Trace (`POST /api/v1/assistant/ask`)

1. **User Sends Question:** `AIAssistantPage.jsx` → `assistantService.sendQuery()` → `POST /api/v1/assistant/ask`.
2. **JWT Authentication & Tenant Scope:** `get_current_user_context()` (`app/api/deps.py`) verifies HMAC-SHA256 JWT, checks `FactoryMembership`, and `get_tenant_db()` sets PostgreSQL RLS (`app.factory_id`, `app.user_id`).
3. **Language Detection:** `detect_language()` (`hybrid_rag_service.py`) detects Arabic (`\u0600-\u06FF`) vs English.
4. **Conversation Load/Create:** `HybridRAGService._get_or_create_conversation()` validates `(factory_id, user_id)` ownership on `ai_conversations` and loads the last 8 messages from `ai_messages`.
5. **Security Classification & RBAC:** `AISecurityService.classify_query()` classifies into `credentials`, `injection`, `sensitive`, or `ordinary`. `has_sensitive_read_permission()` checks `role_permissions` for `ai.sensitive_data.read` (`factory_admin` only).
6. **Controlled SQL Retrieval:**
   - `_retrieve_operational_sql()` parses date ranges (`today`, `yesterday`, `last_month`, `this_month`, `last_7_days`) and queries `Incident`, `Event`, `Camera`, `Sensor`, `SafetyRule`, `Department`.
   - `_retrieve_sensitive_admin_sql()` (only when `category == "sensitive"` and `factory_admin` verified) retrieves filtered employee records (`filter_employee_record()`), `Factory` settings, and `EvidenceFile` metadata, and writes an `AIAuditLog` entry.
7. **Semantic / Chunk Retrieval:** `_retrieve_vector_chunks()` queries `ai_document_chunks` filtered by `factory_id` and `classification IN ('ordinary', 'sensitive')` (or `['ordinary']` for non-admins). Uses cosine similarity if real embeddings match dimensions, otherwise Arabic/English lexical scoring.
8. **Prompt & LLM Generation:** `_synthesize_answer()` sends `VERIFIED CONTEXT` + history + strict language instruction to `GroqLLMProvider` (`openai/gpt-oss-120b`), with automatic fallback to deterministic synthesis if the provider fails.
9. **Structured Output & Persistence:** Saves assistant message, `structured_data` (KPIs, Chart.js data, table), `citations`, `suggested_actions` (navigation/remediation), and `follow_up_questions` into `ai_messages`.

---

## 3. Data Sources Integration Matrix

| Data Source | Integration Status | Details |
|---|---|---|
| `incidents`, `events`, `cameras`, `sensors`, `safety_rules`, `departments` | **Actually Integrated** | Queried live via SQLAlchemy ORM in `HybridRAGService._retrieve_operational_sql()`. |
| `users`, `factory_memberships`, `factories`, `evidence_files` | **Actually Integrated (Admin-Only)** | Field-filtered via `AISecurityService` when `ai.sensitive_data.read` is verified. |
| `ai_documents`, `ai_document_chunks` | **Partially Integrated** | Stored in Neon (`pgvector` `VECTOR(1536)`), currently queried with lexical fallback until real embeddings are enabled. |
| `workforce_analytics` (`analytics.py` proxies) | **Available, Not Directly Called by RAG** | Exposed via `/api/v1/analytics/*` and `ReportDataService`; RAG queries the underlying `incidents`/`cameras` tables directly. |
| `reports_generation` | **Available, Not Connected as RAG Source** | Generated PDF/Excel files on disk are not indexed into `ai_document_chunks`. |
