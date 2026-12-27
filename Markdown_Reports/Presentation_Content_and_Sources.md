# Operix Graduation Presentation — Content & Sources Reference

**Deliverable:** `كتاب المشروع/Operix_Premium_Graduation_Presentation.pptx` (26 fully editable 16:9 slides, native Microsoft PowerPoint animations & transitions; no PDF generated per project owner request).

**Project Title:** OPERIX — Multi-Department Industrial Operations, Custom Constraints & Safety Intelligence Platform  
**University:** Menoufia National University — Faculty of Computers & Artificial Intelligence  
**Programs:** IoT & Big Data Analytics · Machine Learning & Data Science (2026–2027)  
**Supervisor:** Dr. Ahmed Yousry

---

## 1. Exact Team Attribution Authority

All 6 Team Member Introduction Slides and section assignments strictly follow `Operix_Team_Architecture_v3.png`:

| # | Intro Slide | Team Member | Role | Tier | Owned Modules & Tasks |
|---|---|---|---|---|---|
| 1 | Slide 7 | **Mahmoud Abdelghany Mahmoud** | CV / IoT Pipeline & Proximity Engineer | Tier 1 (CV & AI Perception) | Worker–Machine Distance, RTSP Stream Ingestion, Worker Tracking (Worker-to-machine distance estimation in CV, RTSP camera integration & FFmpeg, YOLO + ByteTrack tracking, Edge-to-cloud system integration) |
| 2 | Slide 9 | **Mohamed Atef Mohmed Ali Shaheen** | Computer Vision & PPE Safety AI Engineer | Tier 1 (CV & AI Perception) | PPE Safety Detection, Dataset Curation & Audit (YOLO11s Hardhat & Safety Vest modeling, Real-time compliant vs. violation detection, 3,661-image PPE dataset audit, Precision/recall & confusion-matrix evaluation) |
| 3 | Slide 11 | **Mohamed Salah Ali** | Fall Detection, Thermal AI & Database Engineer | Tier 1 (CV & AI Perception) | Worker Fall Detection, Database Management, Thermal & Re-ID (Pose-based fall detection with 17 keypoints + state machine, GMDCSA-24 validation, Multi-tenant PostgreSQL schema & migrations, Thermal/fire/Re-ID design) |
| 4 | Slide 15 | **Saif Sameh Fathy Elsawey** | Backend & Rule Engine Engineer | Tier 2 (Backend, Rule Engine & Data Science) | Multi-Channel Alerts, No-Code Rule Builder Backend Engine (FastAPI & WebSockets server, Polygon rule evaluator, Evidence recording, Telegram/SMS/Email alerts) |
| 5 | Slide 17 | **Abdallah Waleed Kamal Mousa** | Team Lead, Data Science & AI Assistant Engineer | Tier 2 (Backend, Rule Engine & Data Science) | Workforce Analytics, AI Assistant & Automated Reports (Net working hours & idle time algorithms, Movement heatmaps, LLM/RAG AI assistant, Automated reports) |
| 6 | Slide 19 | **Toka Medhat Fathy** | Frontend & UI/UX Engineer | Tier 3 (Presentation & UI) | Main Monitoring Dashboard, No-Code Rule Builder UI (Interactive React UI, Live camera streams & alert popups, Visual polygon zone canvas, Analytics charts, Heatmaps visualization, Incident evidence viewer) |

---

## 2. Slide-by-Slide Content & Source Mapping

| Slide | Section / Title | Primary Visuals & Verified Sources |
|---|---|---|
| 1 | **OPERIX — Cinematic Cover** | Official uploaded Operix emblem, custom dark-industrial smart-factory visual, team roster & Dr. Ahmed Yousry |
| 2 | **The Vision** | Control-room visual + 4 core value pillars (Edge AI on GPU, Instant Feedback, No-Code Governance, Bilingual AI) |
| 3 | **The Real-World Problem** | Hazardous industrial warehouse visual + 5 engineering barriers |
| 4 | **Our Solution** | 6 verified edge-to-cloud platform capability cards (`VERIFIED LIVE` / `VERIFIED PROD`) |
| 5 | **Market Landscape & Competitive Comparison** | 4 competitor cards (`Carrot Vision` Egypt, `Intenseye` US, `viAct` Hong Kong, `Protex AI` Ireland) + 8-row editable comparison matrix highlighting Operix's Edge+Cloud, FORCE RLS, No-Code Rules & Bilingual Hybrid RAG differentiation |
| 6 | **Team Architecture (3 Tiers)** | 3-tier breakdown with circular team portraits derived directly from `Operix_Team_Architecture_v3.png` |
| 7 | **Meet the Engineer — Mahmoud Abdelghany Mahmoud** | Uploaded portrait + Worker–Machine Distance, RTSP Ingestion & Tracking |
| 8 | **Camera Pipeline & Worker–Machine Safety Distance** | Industrial IP camera-to-GPU visual + 4-stage pipeline (`EdgeAgent/streaming/whip_publisher.py`, `mac_tracker.py`) + honest note that Worker–Machine Distance awaits real factory machinery for live field calibration |
| 9 | **Meet the Engineer — Mohamed Atef Mohmed Ali Shaheen** | Uploaded portrait + PPE Safety Detection & 3,661-image Dataset Audit |
| 10 | **Real-Time PPE Safety Detection Proof** | Real live production captures (`live_monitoring_helmet_ok.png`, `live_monitoring_no_helmet.png`), YOLO11s `best_v2.pt` metrics (`34.7 ms` GPU, `0.806` Hardhat_Worn, `0.706` Safety_Vest_Worn, `3,661` audited images) |
| 11 | **Meet the Engineer — Mohamed Salah Ali** | Uploaded portrait + Worker Fall Detection, Database Management & Thermal/Re-ID |
| 12 | **Pose-Based Fall Detection** | Pose-skeleton fall visual + GMDCSA-24 v2.1 subject-wise table (`160` videos: Dev `F1=0.924`, Test `F1=0.750`, Standing/Sitting `6/6` recall `1.000`, `23.8 ms` GPU) |
| 13 | **30-Table Multi-Tenant PostgreSQL Schema** | 30-table domain summary table (`backend/app/models/`, Alembic `0000`–`0006`) + `ERD_Part1_Tenant_Readable.png` & `ERD_Part3_Events_Alerts_Readable.png` |
| 14 | **Thermal AI, Fire & Smoke & Re-ID** | Holographic database & thermal heatmap visual + transparent status badges (`SCHEMA & UI READY`, `ADAPTER-READY · WEIGHTS PENDING`, `PLANNED · ROADMAP`, `IN PRODUCTION`) |
| 15 | **Meet the Engineer — Saif Sameh Fathy Elsawey** | Uploaded portrait + exact Tier 2 modules & 4 tasks |
| 16 | **FastAPI Server, Rule Evaluation & Alerting** | `Sequence_Part1_Readable.png` + 4 core backend cards (`backend/app/routers/`, `services/rule_engine.py`, `services/alert_service.py`) |
| 17 | **Meet the Engineer — Abdallah Waleed Kamal Mousa** | Uploaded portrait + exact Tier 2 modules & 4 tasks |
| 18 | **Database-Grounded AI Assistant & Workforce Analytics** | Real live production capture (`live_ai_assistant_reply.png`) + Hybrid RAG RBAC guardrails + `T_net = T_presence − T_idle − T_breaks` + PDF/Excel reports |
| 19 | **Meet the Engineer — Toka Medhat Fathy** | Newly uploaded portrait (`media_1797881446950_d1d186af.jpg`) + exact Tier 3 modules & 6 tasks |
| 20 | **The Operix Control Room (Live UI Tour)** | Real deployed Vercel screenshots (`live_dashboard.png`, `live_zone_editor.png`) + 4 UX capability cards |
| 21 | **Platform-Wide Security (5-Layer Defense-in-Depth)** | 5-layer security stack verified from `backend/app/core/security.py`, `database.py`, `operix_app` (`NOBYPASSRLS`) & `FORCE RLS` |
| 22 | **Automated Quality Gates & CUDA Benchmarks** | Native editable PowerPoint Bar Chart (CPU `108.0 / 96.4 ms` vs. Quadro P620 CUDA `34.7 / 23.8 ms`, `3.1× / 4.0×` speedup, `79.2 MB` VRAM) + verified test suite table (`309` backend, `33` EdgeAgent, `55` AI/CV, `13/13` frontend, Vite PASS, Actions #61–#63) |
| 26 | **Automated CI/CD & Hybrid Cloud-Edge Topology** | `Deployment_CICD_Topology.png` + 5 infrastructure cards (Vercel, HF Spaces, Supabase, MediaMTX VPS, Windows GPU) |
| 24 | **Transparent Status & Next Horizons** | 3-column honest engineering matrix (Implemented & Verified vs. Partial/Adapter-Ready vs. Future Roadmap) |
| 25 | **Six Engineers · One Platform** | Full 6-member team grid with verified portraits, roles & contributions |
| 26 | **Closing — Questions & Live Demo** | Official Operix logo, acknowledgments to Dr. Ahmed Yousry & examination committee, live Vercel & GitHub links |
