# OPERIX — FINAL KNOWN LIMITATIONS

**Updated:** 2026-12-21 UTC

This document transparently lists every hardware, environment, and external-service boundary that was **NOT** executed live during automated verification so graduation reviewers have an exact, honest picture of system readiness.

---

## 1. Computer Vision Runtime & GPU Hardware Limitations

1. **Ultralytics & CUDA Wheel Not Installed Locally:**
   - Although the host workstation has an NVIDIA `Quadro P620` (`4096 MiB`), `backend\.venv` (Python 3.14.8) does not install heavy CV/ML libraries, and `Python313` has CPU-only `torch 2.13.0+cpu` (`CUDA=False`) without `ultralytics` or `lap`.
   - As a result, live YOLO inference against `weights/best_v2.pt` (`19.2 MB`, valid archive) and `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` (`7.9 MB`, valid archive) and the standalone `Computer Vision/*/tests` suites were **BLOCKED BY ENVIRONMENT** in this session.
   - `AI/tests` (`9 passed, 2 skipped`) verified the multi-model orchestrator, PPE/Fall adapters, cooldowns, and deduplication logic.
2. **Missing Model Asset Filenames:**
   - `Computer Vision/operix-ppe-detection/models/best_repacked.pt` and `yolo26n.pt` (person tracking) are not present in the repository; `weights/best_v2.pt` and `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` are present and valid.

---

## 2. Physical Hardware & Local Streaming Limitations

1. **Physical LAN RTSP/ONVIF Camera:** No physical IP camera was connected on the local LAN during testing. Edge Agent discovery, MAC matching, reconnection backoff, SQLite offline queuing, and event delivery were verified via unit tests and a controlled Edge Agent API simulator (`26 passed, 1 skipped`).
2. **Local MediaMTX + FFmpeg WHIP/WHEP Pipeline:** `EdgeAgent/tests/test_phase_4_3a_pipeline.py` was **SKIPPED** (`1` test) because live local `mediamtx` + `ffmpeg` streaming binaries were not running during the automated suite.
3. **Production Edge Agent Pairing Pending:** Production Supabase currently has `0` registered `edge_agents`. Before demonstrating live Edge Agent streaming against `https://operix-backend.fly.dev`, an administrator must pair the Windows Edge Agent via the UI pairing code (`POST /api/v1/edge/agents/pair`) rather than relying on stale local `.agent_credentials.json`.

---

## 3. External Service & Environment Boundaries

1. **Live Third-Party Email / Telegram / LLM Provider Calls:**
   - External SMTP/Resend email delivery, Telegram Bot API calls, and live remote Groq/OpenAI LLM inference were not invoked during automated tests to avoid credential exposure and external flakiness.
   - All notification delivery paths, retry/abandonment policies, token redaction, and AI RAG security/RBAC/audit flows are verified via automated tests.
2. **Authenticated Full-Browser Playwright Walkthrough Against Live Production:**
   - Playwright Chromium E2E (`10/10` passed) verified all public auth screens, protected-route redirects, image integrity, console cleanliness, and mobile responsiveness against the production Vite build (`Frontend/dist`). Authenticated live-production dashboard mutations were intentionally NOT performed to keep production data clean (`0` fake records rule).
3. **Localhost PostgreSQL Tests in `backend/ai-services/`:**
   - `4` `TestDatabaseLoaderIntegration`/`TestIngestionPipelineIntegration` tests and `2` `TestEndToEndRAG` tests in `backend/ai-services/llm_rag_assistant/tests/` expect a persistent local PostgreSQL server at `localhost:5432` with default credentials; `202/202` pure offline AI-services unit tests passed, and `DatabaseKnowledgeLoader` PostgreSQL RLS context binding was verified in `backend/tests/test_phase5_security_hardening.py`.
4. **Non-Blocking Warnings & Minor Maintenance Items:**
   - Vite production bundle emits a chunk-size advisory (`index-*.js` ~`810 kB` minified / `225 kB` gzipped); functional and builds cleanly.
   - GitHub Actions shows 3 non-blocking Node.js 20 action runtime deprecation notices (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`).
   - Future monthly `sensor_readings_YYYY_MM` partitions must apply `ENABLE/FORCE ROW LEVEL SECURITY` + `tenant_isolation` + explicit `operix_app` DML grants when created by migrations.
