# Operix Graduation Project — Missing Information, Placeholders & Unverified Assets Report

**Audit Date:** 2026-12-21  
**Policy Applied:** Zero fabrication — any missing academic detail, unverified metric, or unimplemented feature is explicitly recorded here and marked with a clear placeholder in the thesis where required.

---

## 1. Remaining Academic Placeholders Requiring Manual Completion Before Printing

| Location in Thesis | Placeholder Text | Information Needed from University / Team |
|---|---|---|
| **Examination Committee Page (Page II)** | `[Internal Examiner Name]` | Official full name and academic title of the Internal Examiner once assigned by the faculty. |
| **Examination Committee Page (Page II)** | `[External Examiner Name]` | Official full name and academic title of the External Examiner once assigned by the faculty. |
| **Student IDs (if requested by department)** | Not present in official template | The provided Menoufia National University cover page and examination committee template do **not** include student ID fields. If your department registrar requests student IDs alongside names, add them beside each of the 6 student names on Page 1. |
| **Supervisor Title Details** | `Dr. Ahmed Yousry` | Used verbatim as supplied by the user. Verify whether the department prefers a full title (e.g., *Assistant Professor* / *Associate Professor*) beneath the signature line. |

---

## 2. Diagrams — Original vs. Missing / Supplemented

| Required / Useful Diagram | Status in Original Repository | Action Taken in Final Thesis |
|---|---|---|
| **Updated 30-Table Full ERD** | Original `DataBase/ERD/ERD.svg` covers the **20-table Core MVP** (`0000_core_mvp_baseline`). The 10 tables added in Migrations `0001`–`0006` (`edge_agents`, `camera_discovery_sessions`, `discovered_cameras`, `edge_pairing_requests`, `ai_conversations`, `ai_messages`, `ai_documents`, `ai_document_chunks`, `ai_audit_logs`, `audit_logs`) are not drawn inside `ERD.svg`. | Embedded original `ERD.svg` as Figure 7 (preserving original visual asset) AND added **Table 7** & **Table 8** documenting all 30 production tables and all 7 migrations completely. |
| **Hybrid Edge-AI, WebRTC & Cloud Architecture Diagram** | Not present as a standalone diagram in `Diagrams/`. | Generated **Figure 3** directly from verified production source code and clearly labeled it as newly generated. |
| **CI/CD & Production Deployment Diagram** | Not present as a standalone diagram in `Diagrams/`. | Generated **Figure 14** directly from `.github/workflows/ci-cd.yml`, `backend/fly.toml`, and `EdgeAgent/start_agent.ps1` and clearly labeled it as newly generated. |
| **UML Class Diagram & Context/DFD Diagram** | Not present in `Diagrams/`. | Architectural entities, service layers, and data flows are covered by the Sequence Diagram (Figure 4), State Machine Diagram (Figure 5), Swimlane Activity Diagram (Figure 6), ERD (Figure 7), and Hybrid Architecture Diagram (Figure 3). |
| **Live Production Camera Screenshot Showing Green/Red Boxes** | No captured screenshot of the upgraded live WebRTC video feed with real green/red bounding boxes was stored in the repo during this session. | Embedded the official `Frontend/figma/Dark/02 · Live Monitoring · Dark.png` mockup (Figure 9) clearly captioned as UI design asset. **Recommendation:** Capture a live screenshot of your physical camera feed with green (`✓ PPE OK`) and red (`✕ No Helmet` / `⚠ FALL`) overlays on the defense laptop and add it to Chapter 6.5 if desired. |

---

## 3. Unimplemented / Partially Implemented Capabilities (Explicitly Not Claimed as Complete)

1. **Person Tracking (`member_1_person_tracking`):** Source code and `PersonTrackingProvider` exist, but detector weights (`yolo26n.pt`) are absent from the repository and the model is not yet instantiated in `EdgeAgent/app/main.py`.
2. **Fire/Smoke, Thermal CV, and Fatigue Detection:** Adapter stubs (`FireAdapter`) and UI pages (`ThermalMonitoringPage.jsx`) exist, but no trained weights or active inference providers are implemented or running.
3. **Centralized Cloud Model Storage & Automatic Edge Model Downloader (OTA):** Documented strictly as **Future Work (Section 9.2)**; weights currently reside locally in the Edge Agent workspace.
4. **Formal External Factory Operator UAT & Industrial Fall Dataset Metrics:** Fall detection quantitative metrics come from the indoor GMDCSA-24 v2.1 public dataset (37 held-out test videos), not live factory floor recordings; formal multi-shift external factory UAT remains future work.
5. **Isolated Edge AI Dependency Manifest:** `EdgeAgent/requirements.txt` currently lists only minimal core dependencies; CUDA PyTorch (`torch==2.6.0+cu124`, `torchvision==0.21.0+cu124`), `ultralytics`, `pyyaml`, and `psutil` were installed inside `EdgeAgent/.venv` and documented in Chapter 8.3.
