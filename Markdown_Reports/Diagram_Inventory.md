# Operix Graduation Project — Diagram & Visual Assets Inventory

**Target Document:** `Operix_Graduation_Documentation_Final/Operix_Graduation_Project_Report.docx` & `.pdf`  
**Generated:** 2026-12-21

---

## 1. Figures Inserted into the Final Graduation Thesis (14 Figures)

| Figure # | Origin Type | Original Repository File Path | Purpose in Thesis | Document Placement |
|---|---|---|---|---|
| **Figure 1** | Original Project Diagram | `Operix_Team_Architecture_v3.png` | Three-tier team architecture and module ownership (Tier 1 CV 50%, Tier 2 Backend & Data Science 33%, Tier 3 Frontend 17%) | Chapter 3 — Section 3.2 (SDLC & Team Organization) |
| **Figure 2** | Original Project Diagram (SVG rasterized to crisp PNG) | `Diagrams/Use Case/Use Case.svg` | UML Use Case Diagram detailing all actors and functional platform capabilities | Chapter 3 — Section 3.3 (Requirements Analysis) |
| **Figure 3** | **Newly Generated from Verified Source Code** | Generated via `gen_arch_diagrams.py` (verified against `EdgeAgent/`, `backend/`, `Frontend/`, `backend/fly.toml`) | Operix Hybrid Edge-AI, WebRTC Streaming (WHIP/WHEP), and Cloud Control Plane Architecture showing local GPU execution, non-persistent live overlays, and Supabase FORCE RLS | Chapter 4 — Section 4.1 (System Architecture) |
| **Figure 4** | Original Project Diagram | `Diagrams/Sequence/Operix_Sequence_Diagram.png` | End-to-end UML Sequence Diagram for violation detection, incident persistence, camera disconnect recovery, and authorized AI Assistant querying | Chapter 4 — Section 4.1 (System Architecture) |
| **Figure 5** | Original Project Diagram (SVG rasterized to crisp PNG) | `Diagrams/State/State.svg` | UML State Machine Diagram covering Platform, Active Monitoring, Data Source, and Incident lifecycles | Chapter 4 — Section 4.1 (System Architecture) |
| **Figure 6** | Original Project Diagram (SVG rasterized to crisp PNG) | `Diagrams/Activity/Activity.svg` | Cross-functional Swimlane UML Activity Diagram coordinating all system actors | Chapter 4 — Section 4.1 (System Architecture) |
| **Figure 7** | Original Project Diagram (SVG rasterized to crisp PNG) | `DataBase/ERD/ERD.svg` | Core MVP 20-table PostgreSQL Multi-Tenant ERD with composite foreign keys and RLS conventions (complemented by Table 7 listing all 30 production tables) | Chapter 4 — Section 4.2 (Database Design) |
| **Figure 8** | Live Production Screenshot | Live capture from `https://operix-graduation-project-2027.vercel.app/` | Deployed Factory Overview Dashboard (KPIs, incident timeline, recent PPE/Fall incidents) | Chapter 4 — Section 4.3 (User Interface Design) |
| **Figure 9** | Live Production Screenshot | Live capture from `https://operix-graduation-project-2027.vercel.app/monitoring` | Deployed Live Monitoring Surveillance Control Room (registered Operix camera, WebRTC player, source health) | Chapter 4 — Section 4.3 (User Interface Design) |
| **Figure 10** | Live Production Screenshot | Live capture from `https://operix-graduation-project-2027.vercel.app/rules/zones` | Deployed Geofence Zone Editor polygon calibration canvas | Chapter 4 — Section 4.3 (User Interface Design) |
| **Figure 11** | Live Production Screenshot | Live capture from `https://operix-graduation-project-2027.vercel.app/assistant` | Deployed Bilingual Hybrid RAG AI Safety Assistant with animated welcome stage & conversation history | Chapter 4 — Section 4.3 (User Interface Design) |
| **Figure 12** | Original Evaluation Asset | `results/training_curves_screenshot.png` | PPE YOLO11s 100-epoch training and validation loss, precision, recall, mAP@50, and mAP@50-95 curves | Chapter 6 — Section 6.4.1 (PPE Evaluation Metrics) |
| **Figure 13** | Original Evaluation Asset | `results/confusion_matrix_v2_screenshot.png` | PPE v2 model confusion matrix across all four classes (`Hardhat_Worn`, `Hardhat_Not_Worn`, `Safety_Vest_Worn`, `Safety_Vest_Not_Worn`) and background | Chapter 6 — Section 6.4.1 (PPE Evaluation Metrics) |
| **Figure 14** | **Newly Generated from Verified Source Code** | Generated via `gen_arch_diagrams.py` (verified against `.github/workflows/ci-cd.yml`, `backend/fly.toml`, `EdgeAgent/start_agent.ps1`) | Operix CI/CD Pipeline and Hybrid Production Deployment Topology | Chapter 8 — Section 8.1 (Deployment Strategy) |

---

## 2. Cover & Template Visual Assets Preserved

- **Menoufia National University Official Seal:** Extracted directly from the provided university `.docx` template (`word/media/image1.png`) and placed centered at the top of the Cover Page.

---

## 3. Additional Repository Visual Assets Discovered (Not Inserted — Catalogued for Completeness)

| Asset Location | Count / Type | Reason Not Embedded in Main Thesis |
|---|---|---|
| `Frontend/figma/Dark/*.png` & `Frontend/figma/Light/*.png` | 54 UI screen mockups (27 Dark + 27 Light) | 4 representative flagship Dark screens embedded to keep thesis focused and avoid visual repetition; all 54 screens remain archived in `Frontend/figma/`. |
| `results/confusion_matrix_screenshot.png` & `results/confusion_matrix_normalized_screenshot.png` | 2 earlier/v1 PPE confusion matrices | Replaced by the newer deployed v2 confusion matrix (`confusion_matrix_v2_screenshot.png`). |
| `results/prediction_examples/*.png` | 3 raw inference test screenshots | Includes personal close-up selfie and non-industrial car negative sample; omitted to maintain formal academic presentation standards. |
| `Frontend/public/backgrounds/*.jpg` & `Operix UI/*.png` | 11 decorative web backgrounds & logos | Decorative UI backgrounds, not technical engineering diagrams. |
| `Companies_Logo/*` | 5 external company logos | Unrelated to thesis technical architecture; excluded. |
