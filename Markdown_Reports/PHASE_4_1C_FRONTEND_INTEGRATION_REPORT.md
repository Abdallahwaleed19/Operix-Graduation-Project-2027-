# Operix — Phase 4.1C: Frontend Events, Alerts & Live Detection Integration Report

**Date:** 2026-12-15  
**Scope:** Phase 4.1C Frontend integration only — Live Monitoring bounding boxes, Events page, Alerts page, Incident duration/linkage, and WebSocket deduplication.  
**Safety Compliance:** Zero Backend, EdgeAgent, AI model weight, database, migration, deployment, or Git changes.

---

## 1. Files Changed and Added

### Added Files
1. **`Frontend/src/utils/detectionGeometry.js`** — `isValidNormalizedBbox`, `mapNormalizedBboxToViewport`, and `buildCameraDetections`.
2. **`Frontend/src/utils/realtimeMerge.js`** — `normalizeWsSafetyEvent`, `mergeRealtimeEvent`, and `mergeRealtimeAlert`.
3. **`Frontend/src/pages/events/EventsPage.jsx`** — Dedicated `/events` page integrated with `GET /api/v1/events` + live `safety_event` WebSocket updates.
4. **`Frontend/src/pages/alerts/AlertsPage.jsx`** — Dedicated `/alerts` page displaying live `alert_created` WebSocket broadcasts and active incident alert states, with explicit notice of missing `/api/v1/alerts` REST routes.
5. **`Frontend/tests/phase_4_1c.test.mjs`** — Node unit tests for bounding-box geometry, `object-fit: cover` resize mapping, simultaneous detections, fall `ended` clearing, and WS deduplication.
6. **`PHASE_4_1C_FRONTEND_INTEGRATION_REPORT.md`** — This report.

### Modified Files
1. **`Frontend/src/components/common/WebRTCPlayer.jsx`** — Added `onVideoDimensions` callback via `onLoadedMetadata` (`videoWidth`, `videoHeight`).
2. **`Frontend/src/components/common/CameraFeedCard.jsx`** — Added `ResizeObserver` on `.camera-feed-viewport` and replaced hardcoded box styles with `mapNormalizedBboxToViewport(d, containerSize, videoSize, 'cover')`.
3. **`Frontend/src/pages/monitoring/LiveMonitoringPage.jsx`** — Removed hardcoded `22%/28%/120px/95px` box and non-existent `latestEvent.severity`; wired `buildCameraDetections(camEvents)`.
4. **`Frontend/src/pages/dashboard/FactoryOverviewPage.jsx`** — Replaced `detections={[]}` with `buildCameraDetections(camEvents)` from `DataContext.events`.
5. **`Frontend/src/context/DataContext.jsx`** — Added `alerts` state, incremental deduplicated handling for `safety_event` and `alert_created`, and targeted `incidentService.getIncidents()` refresh on `incident_created`/`incident_updated`.
6. **`Frontend/src/pages/incidents/IncidentsPage.jsx`** — Added incident Duration calculation (`opened_at` -> `resolved_at || last_event_at`) and Linked Events / Alerts counts in the detail inspector.
7. **`Frontend/src/App.jsx` & `Frontend/src/components/common/Sidebar.jsx`** — Registered `/events` and `/alerts` protected routes and sidebar navigation entries.

---

## 2. Existing API & WebSocket Contracts Used

- **Events REST:** `GET /api/v1/events` (`camera_id`, `event_type`, `limit`, `offset`) returning `EventResponse[]` (`id`, `factory_id`, `event_type`, `camera_id`, `rule_id`, `incident_id`, `detected_at`, `confidence`, `track_ref`, `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h`, `details`).
- **Incidents REST:** `GET /api/v1/incidents`, `PATCH /api/v1/incidents/{id}/acknowledge`, `PATCH /api/v1/incidents/{id}/resolve`, `GET /api/v1/evidence?incident_id=...`.
- **WebSocket (`/ws/v2/events?ticket=...`):**
  - `safety_event`: `data` (`event_id`, `event_type`, `event_state`, `camera_id`, `timestamp`, `confidence`, `track_id`, `bbox_normalized: [x, y, w, h]`, `rule_id`, `incident_id`, `should_notify`, `details`).
  - `alert_created`: `data` (`alert_id`, `incident_id`, `severity`, `message`, `status`, `deliveries_queued`).
  - `incident_created` / `incident_updated`: triggers `incidentService.getIncidents()` refresh.

---

## 3. Bounding-Box Coordinate System & Conversion Logic

- **Producer Contract:** `EventService.normalize_coordinates()` persists normalized `[0.0, 1.0]` `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h` (and broadcasts `bbox_normalized: [x, y, w, h]` over WS).
- **Viewport Conversion (`mapNormalizedBboxToViewport`):**
  - Rejects missing, `NaN`, non-positive `w`/`h`, or out-of-range boxes.
  - Because `WebRTCPlayer` renders `<video style={{ objectFit: 'cover' }}>`, when container dimensions (`ResizeObserver`) and `videoWidth`/`videoHeight` (`onLoadedMetadata`) are known, `scale = Math.max(cw / vw, ch / vh)` and `offsetX = (cw - vw * scale) / 2`, `offsetY = (ch - vh * scale) / 2` map normalized video coordinates into exact visible pixel coordinates clamped to the container.
  - Falls back to normalized percentages before video metadata loads.
- **Simultaneous Detections & `started`/`ongoing`/`ended` (`buildCameraDetections`):**
  - Supports multiple simultaneous boxes per camera (deduplicated by `event_type:track_ref`).
  - Excludes `ended` events and clears older `started`/`ongoing` detections of the same `event_type` once a newer `ended` event arrives.

---

## 4. Tests, Lint & Build Results

1. **Frontend Unit Tests:**
   ```powershell
   node --test Frontend/tests/phase_4_1c.test.mjs
   ```
   - **Result:** **4 passed, 0 failed** (`120.7ms`) — covers bbox validation, `object-fit: cover` resize mapping, simultaneous detections + `ended` fall clearing, and WS reconnect deduplication.
2. **Production Build:**
   ```powershell
   npm run build
   ```
   - **Result:** **Passed** (`vite v6.4.6`, `1672 modules transformed`, built in `4.39s`).
3. **ESLint:** Not configured in `Frontend/package.json` (`scripts` only has `dev`, `build`, `preview`; no `eslint` dependency).
4. **Live Browser Verification:** Not executed in Phase 4.1C (no running local backend/MediaMTX/EdgeAgent session was launched in this phase).

---

## 5. Exact Missing Backend Contracts & Remaining Limitations

1. **Missing `/api/v1/alerts` REST Router (`backend/app/api/v1/router.py`):**
   - No `GET /api/v1/alerts`, `GET /api/v1/alerts/{id}`, `PATCH /api/v1/alerts/{id}/acknowledge`, or `PATCH /api/v1/alerts/{id}/resolve` endpoints exist on the backend.
   - `AlertsPage` therefore displays live `alert_created` WebSocket broadcasts (session-scoped) and active incident alert states without fabricating REST calls or fake acknowledge/resolve buttons.
2. **Server-Side Event Filter Gaps (`GET /api/v1/events`):**
   - `GET /api/v1/events` supports `camera_id`, `event_type`, `limit`, and `offset` only; server-side `severity` and date-range query parameters are not implemented on the backend.
3. **WS Legacy Fallback URL (`websocketService.js`):**
   - Primary path uses `/ws/v2/events?ticket=...` (short-lived ticket via `POST /api/v1/auth/ws-ticket`); legacy fallback `/ws/events?token=...` remains only if ticket acquisition fails, per existing `websocketService.js` contract.
