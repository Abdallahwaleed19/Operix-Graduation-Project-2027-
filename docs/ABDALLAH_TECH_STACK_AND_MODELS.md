# Operix — Actual Tech Stack, Models & Dependencies Inventory

## 1. Actually Implemented & Used Inventory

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

> **Note:** `langchain` and `llama-index` are **NOT** used anywhere in the repository; the RAG pipeline is built cleanly in custom Python/SQLAlchemy without heavy framework overhead.

---

## 2. Recommended Technologies — Not Yet Implemented

| Gap | Recommended Technology | Why Appropriate for Operix |
|---|---|---|
| **Real Embeddings in Production** | **Google Gemini Embeddings** (`text-embedding-004`) or **OpenAI `text-embedding-3-small`** (once funded) or **`intfloat/multilingual-e5-small`** | Enables true semantic vector similarity in `pgvector` for Arabic & English SOPs instead of lexical fallback. |
| **Streaming Chat UX** | **FastAPI `StreamingResponse` (SSE)** | Streams Groq tokens progressively into `AIAssistantPage.jsx` for lower perceived latency. |
| **Persistent Report Registry** | **PostgreSQL `generated_reports` table** | Replaces in-memory `ReportService._registry` so report history survives server restarts. |
| **True Working Hours & Heatmaps** | **`worker_shifts` table + NumPy/OpenCV 2D Gaussian KDE** | Required if shift-based net working hours or `bbox_x/bbox_y` spatial density heatmaps are re-enabled. |
