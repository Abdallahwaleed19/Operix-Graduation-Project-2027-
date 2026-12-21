# Operix Frontend — Setup & Architecture Guide

## Technology Stack

Configured in [`Frontend/package.json`](Frontend/package.json):
- **Framework:** React `^18.3.1` + React DOM `^18.3.1`
- **Routing:** `react-router-dom` `^6.28.0`
- **Bundler:** Vite `^6.0.1` (`@vitejs/plugin-react` `^4.3.4`)
- **Charts & Icons:** `chart.js` `^4.4.7`, `react-chartjs-2` `^5.3.0`, `lucide-react` `^0.468.0`

---

## Setup & Local Execution

1. **Install dependencies:**
   ```powershell
   cd Frontend
   npm install
   ```

2. **Configure environment (`Frontend/.env.example`):**
   ```env
   VITE_API_BASE_URL=http://localhost:8000
   VITE_WS_URL=ws://localhost:8000
   VITE_USE_MOCK_DATA=false
   ```

3. **Run development server:**
   ```powershell
   npm run dev
   ```

4. **Build production bundle (`Frontend/dist/`):**
   ```powershell
   npm run build
   ```

5. **Run unit/contract test scripts (Node test runner):**
   > Note: `Frontend/package.json` currently defines `dev`, `build`, and `preview` scripts (no `"test"` script). Execute the test scripts directly with `node`:
   ```powershell
   cd Frontend
   Get-ChildItem src\services\__tests__\*.test.js | ForEach-Object { node $_.FullName }
   ```

---

## Key Architecture & Stage 5B Hardening

- **Global Error Recovery:** `Frontend/src/main.jsx` wraps the application in `Frontend/src/components/common/ErrorBoundary.jsx` to catch unexpected React render exceptions with retry/reload actions.
- **Race-Safe WebSockets (`Frontend/src/services/websocketService.js`):**
  - Connects via short-lived tickets from `POST /api/v1/auth/ws-ticket` to `/ws/v2/events?ticket=...`.
  - Uses `_connectSeq`, `_manuallyDisconnected`, and active-socket identity checks so React StrictMode unmount/remount or logout aborts in-flight connections cleanly.
  - Disables legacy `?token=` fallback in `PROD` (`import.meta.env?.PROD`) and schedules exponential backoff retries on transient production ticket failures.
- **Realtime Merge (`Frontend/src/utils/realtimeMerge.js`):** Normalizes `camera_id` (including `details.camera_id` fallback) on both `safety_event` and `alert_created` payloads so filtered views on Events and Alerts stay accurate.
- **Live Monitoring & Bounding Boxes:** `LiveMonitoringPage.jsx` supports WebRTC (`WebRTCPlayer.jsx`), simultaneous bounding-box overlays (`buildCameraDetections`), and `?camera=<id>` query filtering from Events/Alerts deep links.
- **Device & Rule Edit Resilience:** `EditCameraPage.jsx`, `EditSensorPage.jsx`, and `EditRulePage.jsx` show loading states while `DataContext` syncs, fall back to direct `get*ById(id)` fetches on deep-link reloads, preserve masked `rtsp://***:***@` credentials when unchanged, and propagate `clear_scope: true` on rule updates (`ruleService.js`).
- **Role-Aware Views & Status Styling:**
  - `ProfilePage.jsx` and `UsersRolesPage.jsx` skip `GET /api/v1/roles` for `Viewer` users (preventing 403 banners), let admins/managers persist profile display names via `PATCH /api/v1/users/{id}`, and provide inline role selectors for authorized managers/admins.
  - `FactorySettingsPage.jsx` preserves any backend factory `timezone` dynamically in the selector.
  - `IncidentsPage.jsx` displays `resolved_at` and supports `?incident=<id>` deep-links; `ReportsPage.jsx` falls back to `generated_at`; `EventsPage.jsx` and `AlertsPage.jsx` use Operix `.status-pill` CSS classes.

---

## Known Incomplete Frontend Items

- **`ZoneEditorPage.jsx`:** UI canvas exists, but zone polygons have no persistent backend REST save endpoint yet.
- **Notification Targets CRUD (`FactorySettingsPage.jsx` / `factoryService.js`):** Notification targets listing/creation UI depends on backend factory target endpoints not yet exposed.
