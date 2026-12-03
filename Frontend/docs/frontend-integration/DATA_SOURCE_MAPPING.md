# Frontend Data Source Mapping

| Page / Component | Route | Service | Data Source | Status |
| :--- | :--- | :--- | :--- | :--- |
| `LoginPage`, `ProfilePage` | `/login`, `/profile` | `authService` | PostgreSQL `User` via `/api/v1/auth/login`, `/me`, `/refresh`, `/logout` | **Live API** |
| `FactoryOverviewPage` | `/`, `/dashboard` | `analyticsService` | PostgreSQL via `/api/v1/analytics/overview`, `/summary` | **Live API** |
| `WorkforceAnalyticsPage` | `/analytics` | `analyticsService` | PostgreSQL via `/api/v1/analytics/*` | **Live API** |
| `IncidentsPage` (Table & Actions) | `/incidents` | `incidentService` | PostgreSQL `Incident` via `/api/v1/incidents/*` | **Live API** |
| `IncidentsPage` (Evidence Modal) | `/incidents` | `incidentService` | PostgreSQL `EvidenceFile` via `/api/v1/evidence/*` | **Live API** |
| `CamerasPage`, `EditCameraPage`, `LiveMonitoringPage` | `/monitoring`, `/settings/cameras*` | `cameraService` | PostgreSQL `Camera` via `/api/v1/devices/cameras*` | **Live API** |
| `SensorsPage`, `EditSensorPage`, `ThermalMonitoringPage` | `/thermal`, `/settings/sensors*` | `sensorService` | PostgreSQL `Sensor` & `SensorReading` via `/api/v1/devices/sensors*` | **Live API** |
| `UsersRolesPage`, `RoleMatrixPage` | `/settings/users`, `/settings/roles` | `userService` | PostgreSQL `User`, `Role`, `Permission` via `/api/v1/users*`, `/roles*` | **Live API** |
| `FactorySettingsPage` | `/settings/factory` | `factoryService` | PostgreSQL `Factory` via `/api/v1/factories/current` | **Live API** |
| `RuleBuilderPage`, `EditRulePage` | `/rules`, `/rules/edit/:id` | `ruleService` | PostgreSQL `SafetyRule` via `/api/v1/rules/*` | **Live API** |
| `AIAssistantPage` | `/assistant` | `assistantService` | FastAPI RAG + Actions (`/api/v1/assistant/*`) | **Live API** |
| `ReportsPage` | `/reports` | `reportService` | PostgreSQL + File Storage (`/api/v1/reports/*`) | **Live API** |
| `AppLayout` (Real-Time Stream) | `*` (Authenticated) | `websocketService` | Redis + FastAPI WS (`/ws/v2/events`) | **Live WS** |
| `HeatmapsTrackingPage` | `/heatmaps` | *None* | Redirects to `/analytics` | **Removed** |
