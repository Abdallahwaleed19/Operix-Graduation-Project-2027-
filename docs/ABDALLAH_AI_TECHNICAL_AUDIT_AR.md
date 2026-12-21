# التقرير الفني الشامل — دور Team Lead, Data Science & AI Assistant Engineer (عبد الله وليد)

> **نطاق التقرير:** فحص تقني مبني على الأدلة الفعلية داخل مستودع **Operix** (الكود المصدري، قاعدة البيانات، الـ APIs، الواجهة الأمامية، والاختبارات) للمهام الأربع الرسمية المسندة إلى عبد الله وليد، دون اختلاق أي ميزة غير موجودة.

---

## Part A — Executive Summary (الملخص التنفيذي)

في منصة **Operix — Industrial AI Safety Platform**، يتولى **عبد الله وليد** قيادة مسار علوم البيانات والذكاء الاصطناعي (**Team Lead, Data Science & AI Assistant Engineer**)، ويشمل النطاق الرسمي أربع مهام رئيسية:
1. **Task 1:** خوارزميات صافي ساعات العمل ووقت الخمول (**Net Working Hours & Idle Time**).
2. **Task 2:** توليد خرائط الحركة (**Movement Heatmaps Generation**).
3. **Task 3:** المساعد الذكي للسلامة الصناعية (**LLM/RAG AI Assistant**) للرد على الاستفسارات التشغيلية باللغتين العربية والإنجليزية مع عزل الصلاحيات وحماية البيانات الحساسة.
4. **Task 4:** التوليد الآلي للتقارير (**Automated Reports Generation**) بصيغتي PDF وExcel.

---

## Part B — What I Actually Implemented (التصنيف الفعلي للمهام بالأدلة)

| المهمة | التصنيف الفعلي | الدليل المرجعي في الكود |
|---|---|---|
| **Task 1: Net Working Hours & Idle Time** | **Partially Completed (Proxy Metrics Only)** | [analytics.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/ai-services/workforce_analytics/analytics.py#L11-L18) — لا يوجد جدول `shifts` أو `timesheets`، لذلك تم تنفيذ مقاييس بديلة (Attendance Proxy، Productivity Proxy، Camera Downtime Gaps). |
| **Task 2: Movement Heatmaps Generation** | **Not Implemented (Removed from Specification)** | [HeatmapsTrackingPage.jsx](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/Frontend/src/pages/analytics/HeatmapsTrackingPage.jsx#L1-L10) و`App.jsx:64-65` — تمت إزالتها من مواصفات المشروع وإعادة توجيه `/heatmaps` إلى `/analytics`، ولا يوجد محرك مصفوفات كثافة في الباك اند. |
| **Task 3: LLM/RAG AI Assistant** | **Completed & Operational (Hybrid RAG + Groq LLM; Embeddings Mocked)** | [hybrid_rag_service.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/app/services/hybrid_rag_service.py)، [ai_security_service.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/app/services/ai_security_service.py)، [assistant.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/app/api/v1/endpoints/assistant.py)، و[AIAssistantPage.jsx](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/Frontend/src/pages/assistant/AIAssistantPage.jsx). |
| **Task 4: Automated Reports Generation** | **Completed (Deterministic Code Generation — No LLM)** | [report_service.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/ai-services/reports_generation/services/report_service.py)، [pdf_generator.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/ai-services/reports_generation/generators/pdf_generator.py)، و[excel_generator.py](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/backend/ai-services/reports_generation/generators/excel_generator.py). |

---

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

---

## Part D — LLM/RAG Deep Explanation (التفصيل العميق للـ RAG)

راجع أيضاً الملف المخصص [ABDALLAH_RAG_ARCHITECTURE.md](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/docs/ABDALLAH_RAG_ARCHITECTURE.md).

1. **LLM الفعلي في الإنتاج:** `GroqLLMProvider` (`openai/gpt-oss-120b`) عبر `https://api.groq.com/openai/v1/chat/completions` مع آلية إعادة محاولة (3 محاولات مع Exponential Backoff).
2. **Embeddings:** حالياً في الإنتاج `EMBEDDING_PROVIDER=mock` (`MockEmbeddingProvider` بـ 384 بُعداً مع مرادفات عربية-إنجليزية) لأن Groq لا يوفر Embeddings API ومفتاح OpenAI أرجع `credit_balance_exhausted`. أثناء الاستعلام عبر `HybridRAGService._retrieve_vector_chunks()` يتم البحث بالـ cosine similarity إذا تطابقت الأبعاد، وإلا يُستخدم تطابق الكلمات المفتاحية العربية والإنجليزية مع تصفية `factory_id` و`classification`.
3. **قاعدة المتجهات:** تم تفعيل `pgvector` (`0.8.7`) وإنشاء جدول `ai_document_chunks` بعمود `VECTOR(1536)` على Neon (مع `VectorOrJSON` في `app/models/ai.py` لدعم SQLite في الاختبارات).
4. **الأمان وعزل الصلاحيات:**
   - تصنيف الاستعلام (`AISecurityService.classify_query`): `credentials` (مرفوض للجميع حتى الأدمن)، `injection` (مرفوض للجميع)، `sensitive` (يتطلب `ai.sensitive_data.read` المقصورة على `factory_admin` فقط)، `ordinary` (متاح حسب الدور).
   - Rate Limiting للبيانات الحساسة (20 طلب/دقيقة لكل مستخدم ومصنع) + Audit Logging في `ai_audit_logs` + منع `viewer` من تنفيذ أي إجراء تعديل في `AIActionService`.

---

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

---

## Part F — Automated Reports (التقارير الآلية — Task 4)

- **الآلية:** توليد برمجي حتمي (Deterministic) بالكامل بدون LLM.
- **المدخلات:** `WorkforceAnalyticsService` + استعلامات `ReportRepository`.
- **الأنواع المدعومة:** `workforce`, `incident`, `camera_coverage`, `comprehensive_safety`.
- **الصيغ المدعومة:** `pdf` (عبر `reportlab 4.4.10`) و`excel` (عبر `openpyxl 3.1.5`) — **CSV غير مدعوم**.
- **القيود:** التوليد عند الطلب فقط (On-demand، لا يوجد جدول زمني)، وسجل التقارير `_registry` محفوظ في الذاكرة المؤقتة بينما الملفات نفسها محفوظة على القرص (`/data/storage/reports`).

---

## Part G, H, I — Presentation Script, 20+ Q&A, and Demo Plan
تم تخصيص الملف الكامل [ABDALLAH_PROFESSOR_PRESENTATION_AR.md](file:///d:/Menoufia%20National%20University%202026-2027/Faculty_of_Computers_&_Artificial_Intelligence/Level%204/Graduated%20Project%202026-2027/Operix/docs/ABDALLAH_PROFESSOR_PRESENTATION_AR.md) لسكريبت العرض أمام الدكتور، وأكثر من 20 سؤالاً متوقعاً بإجاباتها الدقيقة، وخطة العرض العملي (5–10 دقائق).

---

## Part J — Remaining Work and Priorities (الأولويات المتبقية)

1. **حرج قبل التسليم النهائي:**
   - ربط مزود Embeddings حقيقي (مثل OpenAI بعد الشحن أو Gemini/local embeddings) لتفعيل البحث الدلالي المتجهي الكامل داخل `pgvector` بدلاً من `mock`.
   - التأكد من تدفق أحداث حقيقية من `Operix_Cam` إلى `/api/v1/events` في بيئة الإنتاج حتى تظهر بيانات فعلية في الداشبورد والتقارير.
2. **مهم:**
   - حفظ سجل التقارير المُولّدة (`ReportMetadata`) في جدول PostgreSQL دائم بدلاً من `self._registry` في الذاكرة.
   - إضافة SSE Streaming لردود الشات وتلخيص الجلسات الطويلة.
3. **تحسينات مستقبلية اختيارية:**
   - إضافة جدول `shifts` / `work_logs` لحساب صافي ساعات العمل ووقت الخمول الفعلي بدلاً من الـ Proxy.
   - إضافة خط معالجة إحداثيات `bbox_x/bbox_y` لبناء Movement Heatmaps إذا طُلب تفعيلها.
