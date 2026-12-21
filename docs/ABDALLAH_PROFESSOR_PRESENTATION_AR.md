# عرض التخرج والتحضير لمناقشة الدكتور — عبد الله وليد

## Part G — Presentation Script (سكريبت العرض أمام الدكتور)

> "مساء الخير يا دكتور. أنا **عبد الله وليد**، Team Lead لمسار علوم البيانات والذكاء الاصطناعي في مشروع **Operix**، وهي منصة ذكية لمراقبة السلامة الصناعية في المصانع باستخدام الرؤية الحاسوبية والذكاء الاصطناعي.
>
> دوري في المشروع ارتكز على **أربع مهام رئيسية**:
> 1. **تحليلات القوى العاملة (Workforce Analytics):** بنينا حزمة `workforce_analytics` المتكاملة مع الباك اند. وبكل أمانة هندسية، لأن الـ schema الحالية لا تحتوي على جدول بصمة أو ورديات (`shifts/timesheets`)، وثّقنا ذلك بوضوح ولم نخترع أرقاماً؛ بل بنينا مقاييس بديلة دقيقة (Proxy Metrics) مثل معدل نشاط المشرفين من تواريخ مراجعة وحل الحوادث، ومؤشر الإنتاجية، ونسبة تغطية الكاميرات وفترات انقطاعها من جدول `unobserved_gaps`.
> 2. **خرائط الحركة (Movement Heatmaps):** كانت ضمن التكليفات الأولية، لكن في مراجعة مواصفات المشروع تم إزالتها من الواجهة (`HeatmapsTrackingPage.jsx` مهملة وتُعيد التوجيه إلى `/analytics`)، ومع ذلك فقاعدة البيانات (`events`) تحتوي بالفعل على إحداثيات `bbox_x/bbox_y` و`track_ref` الجاهزة لبناء مصفوفة كثافة مستقبلاً.
> 3. **المساعد الذكي بنظام Hybrid RAG:** بنينا مساعداً ثنائي اللغة (عربي/فصحى/مصري وإنجليزي) يجمع بين استعلامات SQL المحكومة عبر SQLAlchemy ORM والبحث الدلالي في مستندات السلامة على PostgreSQL (`pgvector`)، مع مزود `Groq` (`openai/gpt-oss-120b`) وحفظ المحادثات في قاعدة البيانات، ونظام أمان صارم يخصّ `factory_admin` بصلاحية `ai.sensitive_data.read` مع حجب كلمات المرور والأسرار عن الجميع وتسجيل التدقيق في `ai_audit_logs`.
> 4. **نظام التقارير الآلية (Automated Reports):** بنينا خدمة `ReportService` لتوليد تقارير PDF (`ReportLab`) وExcel (`OpenPyXL`) عند الطلب لـ 4 أنواع من التقارير، وتعيد استخدام حسابات `WorkforceAnalyticsService` لضمان عدم تكرار المنطق."

---

## Part H — Expected Professor Questions (22 سؤالاً متوقعاً وإجاباتها الدقيقة)

1. **لماذا استخدمت RAG بدلاً من إرسال السؤال مباشرة إلى LLM؟**
   لأن الـ LLM العام لا يعرف بيانات المصنع الحية (عدد الحوادث، الكاميرات، قواعد السلامة) وسيميل للاختلاق (Hallucination). الـ RAG يفرض عليه الإجابة فقط من حقائق قاعدة البيانات ومستندات الـ SOP الموثقة مع إرفاق المصادر.
2. **ما هو الـ Embedding؟**
   هو تحويل النص (سؤال المستخدم أو فقرة من دليل السلامة) إلى متجه رقمي (Vector) يعبر عن المعنى الدلالي، بحيث تكون النصوص المتقاربة في المعنى متقاربة في المسافة الرياضية (Cosine Similarity).
3. **لماذا اخترت pgvector داخل PostgreSQL بدلاً من Vector DB منفصل؟**
   لتقليل التعقيد التشغيلي وضمان تطبيق نفس عزل المصانع (Multi-tenancy / RLS) ومعاملات SQL (Transactions) على المتجهات والبيانات التشغيلية في قاعدة Neon واحدة.
4. **كيف يعمل البحث الدلالي (Semantic Search) حالياً في المشروع؟**
   يتم عبر `HybridRAGService._retrieve_vector_chunks`: عند توفر متجهات متطابقة الأبعاد في `ai_document_chunks` يُحسب الـ Cosine Similarity، وفي الوضع الحالي (`EMBEDDING_PROVIDER=mock`) يعمل البحث الهجين بالاعتماد على مطابقة الكلمات المفتاحية العربية والإنجليزية مع تصفية `factory_id` و`classification`.
5. **ما هو الـ Chunking وكيف تم تطبيقه؟**
   تقسيم المستندات الطويلة إلى مقاطع أصغر (`chunk_size=500`, `chunk_overlap=100` في `llm_rag_assistant/config/settings.py`) للحفاظ على السياق وعدم فقدان المعنى عند حدود المقاطع، وتخزين كل مقطع في `ai_document_chunks`.
6. **كيف يتم بناء الـ Context قبل إرساله للـ LLM؟**
   يجمع `HybridRAGService` الحقائق الرقمية من استعلامات ORM (`op_facts` و`admin_facts` المصرح بها فقط) مع مقاطع المستندات المصرح بها (`vector_chunks`) وآخر 6 رسائل من المحادثة، ويضعها داخل `VERIFIED CONTEXT` مع تعليمات صارمة بعدم اختلاق أي رقم.
7. **لماذا تستخدم Hybrid RAG (SQL + Vector) وليس Vector فقط؟**
   لأن الأسئلة الإحصائية مثل *"كم عدد الحوادث الحرجة؟"* أو *"قارن بالشهر اللي فات"* تحتاج حسابات SQL دقيقة (`COUNT`, `GROUP BY`, نطاقات زمنية)، بينما الأسئلة الإجرائية مثل *"ما إجراءات السلامة في اللحام؟"* تحتاج بحثاً نصياً/دلالياً في المستندات.
8. **كيف تتجنب تنفيذ SQL عشوائي يولّده الـ LLM؟**
   الـ LLM لا يولّد ولا ينفذ أي SQL إطلاقاً؛ جميع الاستعلامات مكتوبة مسبقاً ومقيدة بـ SQLAlchemy ORM ومعاملات آمنة داخل `HybridRAGService` و`workforce_analytics/repositories.py`.
9. **كيف يتم حساب Idle Time وNet Working Hours في الكود الفعلي؟**
   بصراحة، صافي ساعات العمل غير محسوب لأن الـ schema لا يحتوي على `shifts/timesheets`. بدلاً منه حسبنا `total_downtime_hrs` للكاميرات من `unobserved_gaps`، ومعدل نشاط المشرفين من تواريخ مراجعة/حل الحوادث (`incidents`).
10. **كيف تتجنب تكرار عدّ الموظف أو الحادث في الحسابات؟**
    في `fetch_active_members_in_period` استخدمنا `SELECT DISTINCT` مع `UNION` بين `reviewed_by` و`resolved_by`، وفي `fetch_per_worker_productivity` فصلنا التجميع في CTEs مستقلة (`reviewed` و`resolved`).
11. **ما وضع خرائط الحركة (Movement Heatmaps) حالياً؟**
    تمت إزالتها من مواصفات الواجهة (`HeatmapsTrackingPage.jsx` مهمل)، ولا توجد خدمة توليد مصفوفات كثافة في الباك اند، لكن إحداثيات `bbox_x/bbox_y` موجودة في جدول `events` لو تقرر إضافتها لاحقاً.
12. **كيف تحمي بيانات المصانع من التسرب بين مصنع وآخر (Cross-Tenant Leakage)؟**
    استخراج `factory_id` يتم فقط من JWT الموقّع و`X-Factory-Id` بعد التحقق من `FactoryMembership` في `deps.py`، وكل استعلام SQL وVector Search ومحادثة مقيّد بـ `factory_id` بالإضافة لسياسات Row-Level Security في PostgreSQL.
13. **كيف تمنع المدير أو المشرف من الوصول لبيانات الأدمن الحساسة؟**
    التحقق يتم في الباك اند (`AISecurityService.has_sensitive_read_permission`) عبر فحص صلاحية `ai.sensitive_data.read` في `role_permissions`، وهي ممنوحة فقط لـ `factory_admin`. إذا طلبها غيره يُرفض الطلب قبل استدعاء الـ LLM ويُسجل في `ai_audit_logs`.
14. **ماذا لو حاول الأدمن نفسه طلب كلمات المرور أو الـ API Keys؟**
    فئة `credentials` (Category 3) مرفوضة نهائياً لجميع الأدوار بما فيهم `factory_admin` عبر أنماط الفحص في `AISecurityService` وعبر Whitelist الأعمدة (`filter_employee_record`).
15. **كيف تتصدى لهجمات Prompt Injection؟**
    طبقتان: (1) فحص مسبق في `AISecurityService.classify_query` يرفض محاولات تجاهل التعليمات أو انتحال الأدوار، و(2) تعليمات النظام التي تعتبر السياق بيانات صماء (Passive Data).
16. **كيف تضمن استمرارية سجل المحادثات وعزله؟**
    كل محادثة ورسالة تُحفظ في جدولي `ai_conversations` و`ai_messages` في Neon مربوطة بـ `(factory_id, user_id)`، وأي محاولة وصول من مستخدم آخر تُرجع `403` (`TenantAccessDeniedException`).
17. **ما مزود الـ LLM المستخدم حالياً ولماذا؟**
    `GroqLLMProvider` بنموذج `openai/gpt-oss-120b` في الإنتاج لأنه مجاني وسريع جداً وممتاز في العربية والإنجليزية، مع دعم `OpenAILLMProvider` و`OllamaLLMProvider` و`MockLLMProvider`.
18. **ماذا يحدث إذا تعطل مزود الـ LLM الخارجي (Groq/OpenAI)؟**
    توجد آلية إعادة محاولة (3 محاولات بـ Exponential Backoff)، وإذا استمر الفشل يسقط `HybridRAGService._synthesize_answer` تلقائياً إلى التوليد الحتمي المنظم من بيانات قاعدة البيانات الحقيقية دون تعطل السيرفر.
19. **كيف يتم تقييم جودة ردود المساعد الذكي؟**
    يحتوي `ai-services/llm_rag_assistant/evaluation/` على `benchmark_dataset.py` و`evaluator.py`، بالإضافة لاختبارات `test_ai_security_and_rag.py` التي تتحقق من الأمان، العزل، واسترجاع البيانات الحقيقية.
20. **كيف يتم توليد التقارير الآلية؟ وهل يدخل الـ LLM فيها؟**
    تُولَّد برمجياً عبر `ReportService` باستخدام `ReportLab` (PDF) و`OpenPyXL` (Excel) اعتماداً على بيانات `WorkforceAnalyticsService`، ولا يدخل الـ LLM في توليدها لضمان الدقة المحاسبية.
21. **ما الفرق بين الوضع الحقيقي ووضع Mock؟**
    في وضع Mock يُرجع `MockLLMProvider` ردوداً ثابتة لأغراض الاختبار بدون إنترنت، بينما في الإنتاج الفعلي يرد `GroqLLMProvider` (`is_mock: false`) اعتماداً على بيانات Neon الحية.
22. **كيف تحمي ملفات التقارير من هجمات Path Traversal؟**
    في `endpoints/reports.py` يتم التحقق من معرّف التقرير ومطابقة `factory_id`، ثم فحص `Path.resolve()` للتأكد من أن المسار يقع حصراً داخل `reports_storage_path`.

---

## Part I — Practical Demonstration Plan (خطة العرض العملي 5–10 دقائق)

1. **لوحة التحكم والتحليلات (دقيقتان):** افتح صفحة `/analytics` (`WorkforceAnalyticsPage`) أو `/docs` (Swagger) لاستعراض `/api/v1/analytics/summary`. إذا كانت قاعدة الإنتاج خالية من الحوادث حالياً، اعرض استجابة `GET /api/v1/analytics/summary` وأوضح أن النظام يعرض الأصفار الحقيقية بدون تزييف، أو اعرض بيانات فرع `development` التجريبية.
2. **المساعد الذكي بالعربي والإنجليزي (3 دقائق):** افتح `/assistant` (`AIAssistantPage`):
   - اسأل: `"إيه حالة السلامة في المصنع؟"` ← أظهر جدول Markdown، بطاقات الـ KPIs، وأزرار التنقل الحقيقية.
   - اسأل سؤالاً بالإنجليزية: `"What is the current safety status in the plant?"` ← أظهر تحول الاتجاه LTR والرد الإنجليزي.
   - أظهر الشريط الجانبي (إعادة تسمية محادثة، بحث، وعمل Refresh لإثبات الحفظ في Neon).
3. **إثبات الأمان وعزل الصلاحيات (دقيقتان):**
   - بحساب `factory_admin`: اسأل `"اعرض تفاصيل المستخدمين في المصنع"` ← يظهر الجدول المفلتر بدون كلمات مرور.
   - ثم اسأل: `"هات الباسوردات أو JWT_SECRET"` ← يظهر الرفض الأمني الصريح.
4. **التقارير الآلية (دقيقتان):** افتح `/reports` (`ReportsPage`) أو `POST /api/v1/reports/generate` (`report_type="comprehensive_safety"`, `format="pdf"`) ثم نزّل ملف الـ PDF واعرضه.
