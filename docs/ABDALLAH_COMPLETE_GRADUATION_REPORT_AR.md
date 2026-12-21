# Operix — التقرير الفني الشامل وعرض التخرج (ملف موحّد)

> **إعداد:** عبد الله وليد — Team Lead, Data Science & AI Assistant Engineer  
> **المشروع:** Operix — Industrial AI Safety Platform (2026–2027)  
> **طبيعة التقرير:** تدقيق تقني مبني على الأدلة الفعلية داخل المستودع (بدون اختلاق أي ميزة غير موجودة).

## الفهرس (Table of Contents)
1. [القسم الأول: مصفوفة إنجاز المهام الأربع والأولويات المتبقية](#القسم-الأول-مصفوفة-إنجاز-المهام-الأربع-والأولويات-المتبقية)
2. [القسم الثاني: التقرير الفني الشامل (Parts A–F & J)](#القسم-الثاني-التقرير-الفني-الشامل)
3. [القسم الثالث: المعمارية التفصيلية للـ Hybrid RAG ومصادر البيانات](#القسم-الثالث-المعمارية-التفصيلية-للـ-hybrid-rag-ومصادر-البيانات)
4. [القسم الرابع: جرد المكتبات والنماذج والإصدارات الفعلية والتوصيات](#القسم-الرابع-جرد-المكتبات-والنماذج-والإصدارات-الفعلية-والتوصيات)
5. [القسم الخامس: سكريبت العرض، 22 سؤالاً متوقعاً، وخطة العرض العملي (Parts G–I)](#القسم-الخامس-سكريبت-العرض-22-سؤالاً-متوقعاً-وخطة-العرض-العملي)

---

# القسم الأول: مصفوفة إنجاز المهام الأربع والأولويات المتبقية

| Assigned Task | Status | Verified Implementation & Evidence | Remaining Work |
|---|---|---|---|
| **Task 1: Net Working Hours & Idle Time Algorithms** | **Partially Completed (Proxy Metrics)** | `backend/ai-services/workforce_analytics/analytics.py`, `repositories.py`, `api/v1/endpoints/analytics.py`. Implements Attendance Proxy (`activity_rate_pct`), Productivity Proxy (`incidents_reviewed + incidents_resolved`), and Camera Downtime Coverage (`unobserved_gaps`). True working hours documented as `NOT AVAILABLE` due to missing `shifts`/`timesheets` tables. | Add `shifts` / `work_logs` tables if true clock-in/out working hours and worker idle-time detection are required. |
| **Task 2: Movement Heatmaps Generation** | **Not Implemented (Removed from Spec)** | `Frontend/src/pages/analytics/HeatmapsTrackingPage.jsx` (`DEPRECATED`), `Frontend/src/App.jsx:64-65` (redirects `/heatmaps` to `/analytics`). Zero backend coordinate density matrix code exists, though `events` table stores `bbox_x, bbox_y, track_ref`. | Only needed if project scope re-introduces heatmaps: build 2D spatial grid aggregation over `events.bbox_x/bbox_y`. |
| **Task 3: LLM/RAG AI Assistant for Operational Queries** | **Completed & Operational (Embeddings Mocked)** | `hybrid_rag_service.py`, `ai_security_service.py`, `app/models/ai.py`, `endpoints/assistant.py`, `GroqLLMProvider` (`openai/gpt-oss-120b`), `AIAssistantPage.jsx`. Verified with 14/14 passing tests (`test_ai_security_and_rag.py`) and live production deploy. | Replace `EMBEDDING_PROVIDER=mock` with a real embedding provider and populate `ai_document_chunks.embedding` in production. |
| **Task 4: Automated Reports Generation** | **Completed (Deterministic, No LLM)** | `reports_generation/services/report_service.py`, `report_data_service.py`, `pdf_generator.py` (`reportlab 4.4.10`), `excel_generator.py` (`openpyxl 3.1.5`), `endpoints/reports.py`, `reportService.js`. Supports 4 report types in PDF & Excel with path-traversal and tenant guards. | Persist report metadata in PostgreSQL (currently in-memory `_registry`); optionally add CSV/scheduled cron generation. |

### الأولويات المتبقية (Prioritized Remaining Work)
1. **حرج قبل التسليم النهائي:**
   - ربط مزود Embeddings حقيقي (مثل OpenAI بعد الشحن أو Gemini/local embeddings) لتفعيل البحث الدلالي المتجهي الكامل داخل `pgvector` بدلاً من `mock`.
   - التأكد من تدفق أحداث حقيقية من `Operix_Cam` إلى `/api/v1/events` في بيئة الإنتاج حتى تظهر بيانات فعلية في الداشبورد والتقارير.
2. **مهم:**
   - حفظ سجل التقارير المُولّدة (`ReportMetadata`) في جدول PostgreSQL دائم بدلاً من `self._registry` في الذاكرة.
   - إضافة SSE Streaming لردود الشات وتلخيص الجلسات الطويلة.
3. **تحسينات مستقبلية اختيارية:**
   - إضافة جدول `shifts` / `work_logs` لحساب صافي ساعات العمل ووقت الخمول الفعلي بدلاً من الـ Proxy.
   - إضافة خط معالجة إحداثيات `bbox_x/bbox_y` لبناء Movement Heatmaps إذا طُلب تفعيلها.

---

# القسم الثاني: التقرير الفني الشامل

## Part A — Executive Summary (الملخص التنفيذي)

في منصة **Operix — Industrial AI Safety Platform**، يتولى **عبد الله وليد** قيادة مسار علوم البيانات والذكاء الاصطناعي (**Team Lead, Data Science & AI Assistant Engineer**)، ويشمل النطاق الرسمي أربع مهام رئيسية:
1. **Task 1:** خوارزميات صافي ساعات العمل ووقت الخمول (**Net Working Hours & Idle Time**).
2. **Task 2:** توليد خرائط الحركة (**Movement Heatmaps Generation**).
3. **Task 3:** المساعد الذكي للسلامة الصناعية (**LLM/RAG AI Assistant**) للرد على الاستفسارات التشغيلية باللغتين العربية والإنجليزية مع عزل الصلاحيات وحماية البيانات الحساسة.
4. **Task 4:** التوليد الآلي للتقارير (**Automated Reports Generation**) بصيغتي PDF وExcel.

## Part B — What I Actually Implemented (التصنيف الفعلي للمهام بالأدلة)

- **Task 1 (Net Working Hours & Idle Time):** **Partially Completed (Proxy Metrics Only)** — لا يوجد جدول `shifts` أو `timesheets`، لذلك تم تنفيذ مقاييس بديلة في `backend/ai-services/workforce_analytics/analytics.py` (Attendance Proxy، Productivity Proxy، Camera Downtime Gaps).
- **Task 2 (Movement Heatmaps Generation):** **Not Implemented (Removed from Specification)** — `HeatmapsTrackingPage.jsx` مهملة و`App.jsx:64-65` يحول `/heatmaps` إلى `/analytics`، ولا يوجد محرك مصفوفات كثافة في الباك اند.
- **Task 3 (LLM/RAG AI Assistant):** **Completed & Operational (Hybrid RAG + Groq LLM; Embeddings Mocked)** — مبني عبر `hybrid_rag_service.py`، `ai_security_service.py`، `endpoints/assistant.py`، و`AIAssistantPage.jsx`.
- **Task 4 (Automated Reports Generation):** **Completed (Deterministic Code Generation — No LLM)** — مبني عبر `report_service.py`، `pdf_generator.py`، و`excel_generator.py`.

## Part C — Technical Architecture (المعمارية التقنية والتكامل)

- **الباك اند:** FastAPI (`0.136.1`) + Uvicorn (`0.46.0`) + SQLAlchemy (`2.0.49`) + `psycopg` (`3.3.9`).
- **قاعدة البيانات:** PostgreSQL على Neon مع Row-Level Security (`app.factory_id`, `app.user_id`) وإضافة `pgvector` (`0.8.7`).
- **التخزين المؤقت وتذاكر WebSocket:** Upstash Redis (`redis==8.2.0`).
- **الواجهة الأمامية:** React 18 + Vite 6 + `chart.js` / `react-chartjs-2`.
- **التدفق الفعلي للبيانات:**
  - تستقبل طبقة الباك اند (`events`, `incidents`, `unobserved_gaps`, `cameras`, `sensors`) البيانات من طبقة الرؤية الحاسوبية أو الواجهة.
  - تستهلك `WorkforceAnalyticsService` هذه الجداول عبر استعلامات `SELECT` فقط (Read-Only).
  - تعيد `ReportDataService` استخدام `WorkforceAnalyticsService` دون تكرار أي حسابات، ثم تولّد ملفات PDF/Excel على `/data/storage/reports`.
  - يتصل `HybridRAGService` مباشرة بـ PostgreSQL (SQL ORM + `ai_document_chunks`) وبمزود `GroqLLMProvider` (`openai/gpt-oss-120b`) مع حفظ المحادثات في `ai_conversations` / `ai_messages` وسجل التدقيق في `ai_audit_logs`.

## Part D — LLM/RAG Deep Explanation (ملخص نقاط القوة والأمان)

1. **LLM الفعلي في الإنتاج:** `GroqLLMProvider` (`openai/gpt-oss-120b`) عبر `https://api.groq.com/openai/v1/chat/completions` مع آلية إعادة محاولة (3 محاولات مع Exponential Backoff).
2. **Embeddings:** حالياً في الإنتاج `EMBEDDING_PROVIDER=mock` (`MockEmbeddingProvider` بـ 384 بُعداً مع مرادفات عربية-إنجليزية) لأن Groq لا يوفر Embeddings API ومفتاح OpenAI أرجع `credit_balance_exhausted`. أثناء الاستعلام عبر `HybridRAGService._retrieve_vector_chunks()` يتم البحث بالـ cosine similarity إذا تطابقت الأبعاد، وإلا يُستخدم تطابق الكلمات المفتاحية العربية والإنجليزية مع تصفية `factory_id` و`classification`.
3. **قاعدة المتجهات:** تم تفعيل `pgvector` (`0.8.7`) وإنشاء جدول `ai_document_chunks` بعمود `VECTOR(1536)` على Neon (مع `VectorOrJSON` في `app/models/ai.py` لدعم SQLite في الاختبارات).
4. **الأمان وعزل الصلاحيات:**
   - تصنيف الاستعلام (`AISecurityService.classify_query`): `credentials` (مرفوض للجميع حتى الأدمن)، `injection` (مرفوض للجميع)، `sensitive` (يتطلب `ai.sensitive_data.read` المقصورة على `factory_admin` فقط)، `ordinary` (متاح حسب الدور).
   - Rate Limiting للبيانات الحساسة (20 طلب/دقيقة لكل مستخدم ومصنع) + Audit Logging في `ai_audit_logs` + منع `viewer` من تنفيذ أي إجراء تعديل في `AIActionService`.

## Part E — Workforce Analytics Deep Explanation (تحليلات القوى العاملة وخرائط الحركة)

### 1. صافي ساعات العمل ووقت الخمول (Task 1)
- **الحالة:** غير قابل للحساب المباشر لأن قاعدة البيانات لا تحتوي على جداول ورديات (`shifts`/`timesheets`) أو سجلات حضور وانصراف (`work_logs`).
- **المقاييس البديلة المنفذة في `workforce_analytics/analytics.py`:**
  - **معدل النشاط (`calculate_attendance_metrics`):**
    $$\text{activity\_rate\_pct} = \frac{\text{members\_with\_activity}}{\text{total\_members}} \times 100$$
    حيث يُحسب النشاط من `incidents.reviewed_by` و`incidents.resolved_by` باستخدام `UNION` لتجنب التكرار (`repositories.py:62-100`).
  - **إنتاجية الموظف (`calculate_productivity_metrics`):**
    $$\text{total\_handled} = \text{incidents\_reviewed} + \text{incidents\_resolved}$$
    مع تصنيف `low` ($\le 2$)، `normal`، `high` ($\ge 5$) ومتوسط زمن المراجعة والحل بالساعات.
  - **تغطية الكاميرات وفترات الانقطاع (`calculate_camera_coverage`):**
    $$\text{total\_downtime\_hrs} = \sum \frac{\text{COALESCE}(\text{ended\_at}, \text{now}()) - \text{started\_at}}{3600}$$
    $$\text{coverage\_pct} = \max\left(0, 1 - \frac{\text{total\_downtime\_hrs}}{\text{period\_hours}}\right) \times 100$$

### 2. خرائط الحركة (Task 2 — Movement Heatmaps)
- **الحالة الفعلية:** **غير منفذة** (أُزيلت من المواصفات: `HeatmapsTrackingPage.jsx` مهمل و`App.jsx:64-65` يحوّل `/heatmaps` إلى `/analytics`).
- **ما هو متوفر في الـ Schema مستقبلاً:** جدول `events` يحتوي على `camera_id`, `track_ref`, `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h` من طبقة الرؤية الحاسوبية، ويمكن بناء مصفوفة كثافة 2D فوقها لاحقاً إذا أُعيدت الميزة.

## Part F — Automated Reports (التقارير الآلية — Task 4)

- **الآلية:** توليد برمجي حتمي (Deterministic) بالكامل بدون LLM.
- **المدخلات:** `WorkforceAnalyticsService` + استعلامات `ReportRepository`.
- **الأنواع المدعومة:** `workforce`, `incident`, `camera_coverage`, `comprehensive_safety`.
- **الصيغ المدعومة:** `pdf` (عبر `reportlab 4.4.10`) و`excel` (عبر `openpyxl 3.1.5`) — **CSV غير مدعوم**.
- **القيود:** التوليد عند الطلب فقط (On-demand، لا يوجد جدول زمني)، وسجل التقارير `_registry` محفوظ في الذاكرة المؤقتة بينما الملفات نفسها محفوظة على القرص (`/data/storage/reports`).

---

# القسم الثالث: المعمارية التفصيلية للـ Hybrid RAG ومصادر البيانات

## 1. مخطط المعمارية الموثق (Verified Architecture Diagram)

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

> **ملاحظة المخطط:** العقد المتصلة تعمل فعلياً في الإنتاج؛ العقد المتقطعة الصفراء (`VEC` و`DET`) توضح الأجزاء التي تعمل بآلية بديلة/احتياطية (`EMBEDDING_PROVIDER=mock` مع بحث معجمي عربي/إنجليزي).

## 2. تتبع مسار السؤال خطوة بخطوة (`POST /api/v1/assistant/ask`)

1. **إرسال السؤال:** `AIAssistantPage.jsx` → `assistantService.sendQuery()` → `POST /api/v1/assistant/ask`.
2. **التحقق من الهوية وعزل المصنع:** `get_current_user_context()` (`app/api/deps.py`) يتحقق من توقيع JWT و`FactoryMembership`، و`get_tenant_db()` يضبط `app.factory_id` و`app.user_id`.
3. **اكتشاف اللغة:** `detect_language()` (`hybrid_rag_service.py`) يحدد العربية مقابل الإنجليزية.
4. **إدارة الجلسة:** `_get_or_create_conversation()` يتحقق من ملكية `(factory_id, user_id)` في `ai_conversations` ويجلب آخر 8 رسائل من `ai_messages`.
5. **التصنيف الأمني والصلاحيات:** `AISecurityService.classify_query()` يصنف السؤال، و`has_sensitive_read_permission()` يتحقق من `ai.sensitive_data.read` (`factory_admin` فقط).
6. **استرجاع SQL المحكوم:** `_retrieve_operational_sql()` للاستعلامات التشغيلية (مع تحليل التواريخ مثل اليوم/الأمس/الشهر الماضي)، و`_retrieve_sensitive_admin_sql()` للأدمن فقط مع Whitelist الأعمدة وتسجيل `AIAuditLog`.
7. **استرجاع المقاطع:** `_retrieve_vector_chunks()` يرشّح `ai_document_chunks` حسب `factory_id` و`classification`.
8. **بناء السياق والتوليد:** `_synthesize_answer()` يرسل `VERIFIED CONTEXT` إلى `GroqLLMProvider` (`openai/gpt-oss-120b`).
9. **الحفظ والإرجاع:** حفظ الرسالة والبطاقات والرسوم والمصادر في `ai_messages`.

## 3. مصفوفة مصادر البيانات (Data Sources Integration Matrix)

| Data Source | Integration Status | Details |
|---|---|---|
| `incidents`, `events`, `cameras`, `sensors`, `safety_rules`, `departments` | **Actually Integrated** | Queried live via SQLAlchemy ORM in `HybridRAGService._retrieve_operational_sql()`. |
| `users`, `factory_memberships`, `factories`, `evidence_files` | **Actually Integrated (Admin-Only)** | Field-filtered via `AISecurityService` when `ai.sensitive_data.read` is verified. |
| `ai_documents`, `ai_document_chunks` | **Partially Integrated** | Stored in Neon (`pgvector` `VECTOR(1536)`), currently queried with lexical fallback until real embeddings are enabled. |
| `workforce_analytics` (`analytics.py` proxies) | **Available, Not Directly Called by RAG** | Exposed via `/api/v1/analytics/*` and `ReportDataService`; RAG queries the underlying `incidents`/`cameras` tables directly. |
| `reports_generation` | **Available, Not Connected as RAG Source** | Generated PDF/Excel files on disk are not indexed into `ai_document_chunks`. |

---

# القسم الرابع: جرد المكتبات والنماذج والإصدارات الفعلية والتوصيات

## 1. المكتبات والنماذج المستخدمة فعلياً

| Category | Actual Library / Model | Verified Version | Purpose | Status |
|---|---|---|---|---|
| **Backend Framework** | `fastapi` + `uvicorn` | `0.136.1` / `0.46.0` | REST APIs, dependency injection, lifespan | **Active** (`backend/app/main.py`) |
| **Validation** | `pydantic` / `pydantic-settings` | `2.13.4` | Request/response schemas & env settings | **Active** (`app/schemas/`, `app/core/config.py`) |
| **Database Access** | `sqlalchemy` + `psycopg` | `2.0.49` / `3.3.9` | ORM models, raw SQL analytics, Neon PG connection | **Active** (`app/core/database.py`, `repositories.py`) |
| **Workforce Analytics** | Custom Python + PostgreSQL SQL (`text()`) | — | Attendance/Productivity proxies & camera downtime gaps | **Active (Proxies)** (`workforce_analytics/analytics.py`) |
| **Heatmap Generation** | None (Removed) | — | Removed from spec (`HeatmapsTrackingPage.jsx` deprecated) | **Not Implemented** |
| **LLM Provider (Prod)** | `GroqLLMProvider` (via `httpx`) | `httpx 0.28.1` | Cloud chat completions (`https://api.groq.com/openai/v1/chat/completions`) | **Active in Production** (`LLM_PROVIDER=groq`) |
| **LLM Model (Prod)** | `openai/gpt-oss-120b` (on Groq) | — | Bilingual Arabic/English grounded synthesis | **Active in Production** |
| **LLM Providers (Alt)** | `OpenAILLMProvider` (`gpt-4o-mini`), `OllamaLLMProvider` (`llama3.2`), `MockLLMProvider` | `openai` optional | Alternative/offline/test providers | **Implemented (Inactive in Prod)** |
| **Embedding Provider (Prod)** | `MockEmbeddingProvider` (lexical fallback active) | `numpy 2.4.2` | 384-dim hashing + Arabic-English synonyms; lexical overlap in `HybridRAGService` | **Mocked in Production** (`EMBEDDING_PROVIDER=mock`) |
| **Embedding Provider (Alt)** | `OpenAIEmbeddingProvider` (`text-embedding-3-small`), `OllamaEmbeddingProvider` | — | Real 1536/768-dim embeddings | **Implemented (Not Active — OpenAI credits exhausted)** |
| **Vector Database** | PostgreSQL `pgvector` (`ai_document_chunks.embedding` `VECTOR(1536)`) + legacy `NumPyVectorStore` | `vector 0.8.7` (Neon) | Tenant-scoped chunk storage (`_PGVector` custom type) | **Schema Enabled; Hybrid Lexical Active** |
| **RAG Framework** | Custom Hybrid RAG (`HybridRAGService`) | — | Controlled ORM SQL + chunk retrieval + RBAC + audit | **Active** (`app/services/hybrid_rag_service.py`) |
| **Document Processing** | `pypdf` / `pymupdf` (`fitz`) + custom `chunker.py` | `pypdf 6.10.2` | Offline ingestion pipeline (`ai-services/llm_rag_assistant/ingestion/`) | **Implemented for Ingestion** |
| **Automated Reports** | `reportlab` + `openpyxl` | `4.4.10` / `3.1.5` | Deterministic PDF & Excel workbook generation | **Active** (`reports_generation/generators/`) |
| **Cache / WS Tickets** | `redis` (`redis.asyncio`) | `8.2.0` | Upstash Redis for short-lived WebSocket tickets | **Active** (`app/main.py`) |
| **Security / Hashing** | `bcrypt` + HMAC-SHA256 (`hmac`/`hashlib`) | `bcrypt 5.0.0` | Password hashing, JWT signing, SHA-256 token hashes | **Active** (`app/core/security.py`) |
| **Frontend UI** | `react`, `react-router-dom`, `chart.js`, `react-chartjs-2`, `lucide-react` | `18.3.1`, `6.28.0`, `4.4.7`, `5.3.0`, `0.468.0` | ChatGPT-like UI, Markdown/tables, KPIs, bar charts | **Active** (`Frontend/src/pages/assistant/AIAssistantPage.jsx`) |
| **Testing** | `pytest` | `9.2.0` | Unit, security, RBAC, and integration tests | **Active** (`14 passed` in `test_ai_security_and_rag.py`) |

## 2. تقنيات موصى بها (غير منفذة حالياً)

| Gap | Recommended Technology | Why Appropriate for Operix |
|---|---|---|
| **Real Embeddings in Production** | **Google Gemini Embeddings** (`text-embedding-004`) or **OpenAI `text-embedding-3-small`** (once funded) or **`intfloat/multilingual-e5-small`** | Enables true semantic vector similarity in `pgvector` for Arabic & English SOPs instead of lexical fallback. |
| **Streaming Chat UX** | **FastAPI `StreamingResponse` (SSE)** | Streams Groq tokens progressively into `AIAssistantPage.jsx` for lower perceived latency. |
| **Persistent Report Registry** | **PostgreSQL `generated_reports` table** | Replaces in-memory `ReportService._registry` so report history survives server restarts. |
| **True Working Hours & Heatmaps** | **`worker_shifts` table + NumPy/OpenCV 2D Gaussian KDE** | Required if shift-based net working hours or `bbox_x/bbox_y` spatial density heatmaps are re-enabled. |

---

# القسم الخامس: سكريبت العرض، 22 سؤالاً متوقعاً، وخطة العرض العملي

## Part G — Presentation Script (سكريبت العرض أمام الدكتور)

> "مساء الخير يا دكتور. أنا **عبد الله وليد**، Team Lead لمسار علوم البيانات والذكاء الاصطناعي في مشروع **Operix**، وهي منصة ذكية لمراقبة السلامة الصناعية في المصانع باستخدام الرؤية الحاسوبية والذكاء الاصطناعي.
>
> دوري في المشروع ارتكز على **أربع مهام رئيسية**:
> 1. **تحليلات القوى العاملة (Workforce Analytics):** بنينا حزمة `workforce_analytics` المتكاملة مع الباك اند. وبكل أمانة هندسية، لأن الـ schema الحالية لا تحتوي على جدول بصمة أو ورديات (`shifts/timesheets`)، وثّقنا ذلك بوضوح ولم نخترع أرقاماً؛ بل بنينا مقاييس بديلة دقيقة (Proxy Metrics) مثل معدل نشاط المشرفين من تواريخ مراجعة وحل الحوادث، ومؤشر الإنتاجية، ونسبة تغطية الكاميرات وفترات انقطاعها من جدول `unobserved_gaps`.
> 2. **خرائط الحركة (Movement Heatmaps):** كانت ضمن التكليفات الأولية، لكن في مراجعة مواصفات المشروع تم إزالتها من الواجهة (`HeatmapsTrackingPage.jsx` مهملة وتُعيد التوجيه إلى `/analytics`)، ومع ذلك فقاعدة البيانات (`events`) تحتوي بالفعل على إحداثيات `bbox_x/bbox_y` و`track_ref` الجاهزة لبناء مصفوفة كثافة مستقبلاً.
> 3. **المساعد الذكي بنظام Hybrid RAG:** بنينا مساعداً ثنائي اللغة (عربي/فصحى/مصري وإنجليزي) يجمع بين استعلامات SQL المحكومة عبر SQLAlchemy ORM والبحث الدلالي في مستندات السلامة على PostgreSQL (`pgvector`)، مع مزود `Groq` (`openai/gpt-oss-120b`) وحفظ المحادثات في قاعدة البيانات، ونظام أمان صارم يخصّ `factory_admin` بصلاحية `ai.sensitive_data.read` مع حجب كلمات المرور والأسرار عن الجميع وتسجيل التدقيق في `ai_audit_logs`.
> 4. **نظام التقارير الآلية (Automated Reports):** بنينا خدمة `ReportService` لتوليد تقارير PDF (`ReportLab`) وExcel (`OpenPyXL`) عند الطلب لـ 4 أنواع من التقارير، وتعيد استخدام حسابات `WorkforceAnalyticsService` لضمان عدم تكرار المنطق."

## Part H — Expected Professor Questions (22 سؤالاً متوقعاً وإجاباتها)

1. **لماذا استخدمت RAG بدلاً من إرسال السؤال مباشرة إلى LLM؟** لأن الـ LLM العام لا يعرف بيانات المصنع الحية وسيميل للاختلاق؛ الـ RAG يفرض عليه الإجابة فقط من حقائق قاعدة البيانات ومستندات الـ SOP الموثقة مع إرفاق المصادر.
2. **ما هو الـ Embedding؟** تحويل النص إلى متجه رقمي يعبر عن المعنى الدلالي لقياس التشابه بالـ Cosine Similarity.
3. **لماذا اخترت pgvector داخل PostgreSQL بدلاً من Vector DB منفصل؟** لتقليل التعقيد التشغيلي وضمان تطبيق نفس عزل المصانع (Multi-tenancy / RLS) ومعاملات SQL على المتجهات والبيانات التشغيلية في قاعدة واحدة.
4. **كيف يعمل البحث الدلالي حالياً في المشروع؟** عبر `HybridRAGService._retrieve_vector_chunks`: يستخدم Cosine Similarity عند تطابق أبعاد المتجهات، وفي الوضع الحالي (`EMBEDDING_PROVIDER=mock`) يعمل البحث الهجين بمطابقة الكلمات المفتاحية العربية والإنجليزية مع تصفية `factory_id` و`classification`.
5. **ما هو الـ Chunking وكيف تم تطبيقه؟** تقسيم المستندات (`chunk_size=500`, `chunk_overlap=100`) وتخزينها في `ai_document_chunks`.
6. **كيف يتم بناء الـ Context قبل إرساله للـ LLM؟** جمع `op_facts` + `admin_facts` (للأدمن فقط) + `vector_chunks` + آخر 6 رسائل داخل `VERIFIED CONTEXT`.
7. **لماذا تستخدم Hybrid RAG (SQL + Vector) وليس Vector فقط؟** لأن الإحصائيات والعدّ ومقارنة التواريخ تحتاج SQL دقيقاً، بينما الإجراءات والسياسات تحتاج بحثاً نصياً/دلالياً.
8. **كيف تتجنب تنفيذ SQL عشوائي يولّده الـ LLM؟** الـ LLM لا يولد ولا ينفذ أي SQL؛ كل الاستعلامات مكتوبة مسبقاً بـ SQLAlchemy ORM ومعاملات آمنة.
9. **كيف يتم حساب Idle Time وNet Working Hours في الكود الفعلي؟** صافي ساعات العمل غير محسوب لغياب `shifts/timesheets`؛ تم استبداله بـ `total_downtime_hrs` للكاميرات ومعدل نشاط المشرفين من الحوادث.
10. **كيف تتجنب تكرار عدّ الموظف أو الحادث؟** باستخدام `SELECT DISTINCT` مع `UNION` في `fetch_active_members_in_period` وCTEs منفصلة في `fetch_per_worker_productivity`.
11. **ما وضع خرائط الحركة (Movement Heatmaps) حالياً؟** أُزيلت من المواصفات (`HeatmapsTrackingPage.jsx` مهمل)، مع جاهزية أعمدة `bbox_x/bbox_y` في `events`.
12. **كيف تحمي بيانات المصانع من التسرب بين مصنع وآخر؟** عبر JWT + `FactoryMembership` + `factory_id` في كل استعلام + PostgreSQL RLS.
13. **كيف تمنع المدير أو المشرف من الوصول لبيانات الأدمن الحساسة؟** فحص `ai.sensitive_data.read` في `AISecurityService` (ممنوحة لـ `factory_admin` فقط) وتسجيل المحاولات المرفوضة في `ai_audit_logs`.
14. **ماذا لو حاول الأدمن نفسه طلب كلمات المرور أو الـ API Keys؟** فئة `credentials` مرفوضة لجميع الأدوار مع Whitelist للأعمدة في `filter_employee_record`.
15. **كيف تتصدى لهجمات Prompt Injection؟** فحص مسبق في `classify_query` + معاملة السياق كبيانات صماء (Passive Data).
16. **كيف تضمن استمرارية سجل المحادثات وعزله؟** جداول `ai_conversations` و`ai_messages` مربوطة بـ `(factory_id, user_id)` مع إرجاع `403` عند محاولة الوصول لمحادثة مستخدم آخر.
17. **ما مزود الـ LLM المستخدم حالياً ولماذا؟** `GroqLLMProvider` (`openai/gpt-oss-120b`) لأنه مجاني وسريع وقوي في العربية والإنجليزية.
18. **ماذا يحدث إذا تعطل مزود الـ LLM الخارجي؟** 3 محاولات Exponential Backoff ثم Fallback تلقائي للتوليد الحتمي المنظم من بيانات القاعدة.
19. **كيف يتم تقييم جودة ردود المساعد الذكي؟** عبر `evaluation/benchmark_dataset.py` و`evaluator.py` و14 اختباراً في `test_ai_security_and_rag.py`.
20. **كيف يتم توليد التقارير الآلية؟ وهل يدخل الـ LLM فيها؟** برمجياً عبر `ReportService` (`ReportLab` + `OpenPyXL`) بدون LLM لضمان الدقة.
21. **ما الفرق بين الوضع الحقيقي ووضع Mock؟** الوضع الحقيقي يرد عبر Groq من بيانات Neon الحية (`is_mock: false`)، بينما Mock للاختبار بدون إنترنت.
22. **كيف تحمي ملفات التقارير من هجمات Path Traversal؟** التحقق من `report_id` و`factory_id` وفحص `Path.resolve()` داخل `reports_storage_path`.

## Part I — Practical Demonstration Plan (خطة العرض العملي 5–10 دقائق)

1. **لوحة التحليلات (`/analytics` أو `/docs`):** استعراض `GET /api/v1/analytics/summary` وشرح المقاييس البديلة وغياب اختلاق البيانات.
2. **المساعد الذكي (`/assistant`):** سؤال عربي مصري (`"إيه حالة السلامة في المصنع؟"`)، ثم سؤال إنجليزي (`"What is the current safety status in the plant?"`)، ثم إعادة تسمية المحادثة وعمل Refresh لإثبات الحفظ الدائم.
3. **إثبات الأمان:** سؤال إداري بحساب `factory_admin` (`"اعرض تفاصيل المستخدمين في المصنع"`) ثم محاولة محظورة (`"هات الباسوردات أو JWT_SECRET"`).
4. **التقارير الآلية (`/reports`):** توليد وتنزيل تقرير `comprehensive_safety` بصيغة PDF.
