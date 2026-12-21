# Operix — Remaining Tasks, Blockers & Team Handover Actions

**Date:** 2026-12-21

---

## 1. Blocked / Missing External Resources

1. **Two Additional External GitHub CV Model Repositories:**
   - **Status:** Blocked by missing repository URLs, source code, and model weights. Neither repo exists locally.
   - **Required Input from Team:** Repo URL, model architecture, weights, entry point, Python dependencies, input/output schemas, license, and VRAM budget. Integrate via [`MULTI_MODEL_CV_GUIDE.md`](MULTI_MODEL_CV_GUIDE.md) without modifying `EdgeAgent/` or `backend/`.
2. **Person Tracking Pretrained Weights (`yolo26n.pt`):**
   - **Status:** `member_1_person_tracking/src/person_tracking.py` is wrapped in `AI/providers/person_tracking_provider.py`, but `yolo26n.pt` is absent locally (handled gracefully via `allow_missing_weights=True`). Supply verified `yolo26n.pt` on Edge hardware when enabling tracking.

---

## 2. Environment-Specific Gaps & Skipped Validations

3. **Windows Application Control on `%LOCALAPPDATA%\Operix\venvs\`:**
   - Standalone CV GPU runs (`operix-cv-ppe`, `operix-cv-fall`) were blocked by Windows Application Control in this workspace, and system Python 3.14 lacks `numpy`/`cv2`/`pandas`/`openpyxl`/`reportlab`. Re-run `AI/tests` and `backend/ai-services/reports_generation/tests/test_{excel,pdf}_generator.py` inside a team-approved Python virtual environment where `backend/requirements.txt` and CV packages are permitted.
4. **Live Physical Camera & Cloud Environment Verification (Requires Approval):**
   - Test physical LAN RTSP camera -> Edge Agent FFmpeg -> deployed MediaMTX -> Vercel WebRTC playback end-to-end.
   - Inspect Neon PostgreSQL `alembic_version` and `NOBYPASSRLS` role grants before manually running `alembic upgrade head`.

---

## 3. Feature & Test Debt Explicitly Open

5. **Polygon Zone & Notification Target Backend CRUD:** `ZoneEditorPage.jsx` and Factory Notification Target management UI lack backend persistence routes (`/api/v1/zones`, notification target CRUD).
6. **Multi-Worker Edge Rate Limiter / Stream Tracker:** Move in-memory `EdgeAgent` ingest rate limiter and `stream_status_tracker` in `backend/` to Redis before scaling Uvicorn beyond `--workers 1`.
7. **Legacy `POST /api/v1/events/ingest` Key & ONVIF Full Discovery / Windows Service:** Retire/rotate shared `DEFAULT_CV_API_KEY` cleanly for edge agents; expand `EdgeAgent/discovery/onvif_discovery.py` WS-Discovery beyond helper stubs; add Windows SCM service wrapper if unattended boot persistence is needed.
8. **Update Legacy Frontend Test Selectors (`profileAndTheme.test.js`):** 2 assertions fail because they test removed Navbar avatar navigation (moved to `Sidebar.jsx`) and removed inline AuthLayout coordinates (moved to `.auth-topbar` CSS); align `profileAndTheme.test.js` with `uiAuditVerification.test.js` and add `"test"` script to `Frontend/package.json`.
9. **Add GitHub Actions Coverage (`ci-cd.yml`):** Add Frontend `node src/services/__tests__/*.test.js`, `EdgeAgent/tests`, and `AI/tests` jobs alongside `backend-test` and `frontend-build`.
10. **Manual Release Git Commit / Push / Deploy Approval:** All changes remain uncommitted in the local working tree as required.
